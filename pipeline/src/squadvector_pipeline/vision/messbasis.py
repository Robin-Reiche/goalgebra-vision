"""Messbasis der CV-Kette (Story 8.6): drei Befunde gegen das Referenzsegment.

Ein Mess-Werkzeug wie ``auswahl_gate.py`` und ``heuristik_gate.py``: kein
``JobRunner``, kein Server, kein Schreiben nach ``data/cv/``. Es schreibt
ausschliesslich nach ``--ausgabe``.

Gemessen werden drei Groessen, an denen die Folgeentscheidungen von Epic 8
haengen und die bis hierher nie gemessen wurden:

1. **Fragmentlaengen** je Ground-Truth-Spieler-Track: wie lange eine
   Identitaet in Frames, in Sekunden und in gelaufenen Metern haelt, bevor
   die Vorhersage-ID wechselt.
2. **Reprojektionsfehler nach Entfernung**: der ungeklemmte Abstand zwischen
   projiziertem Bildpunkt und Landmarke, aufgeschluesselt nach der
   Entfernung der Landmarke vom gemessenen Kamera-Standpunkt.
3. **Team-Zuordnung**: unsere ``a``/``b``-Labels gegen das Team-Attribut der
   GSR-Annotation, getrennt nach GSR-Rolle.

Reihenfolge bewusst: Befund 2 braucht keine Detektion und liegt nach wenigen
Minuten vor, der Detektions- und Tracking-Durchlauf fuer Befund 1 und 3
dauert auf 15.000 Frames rund eine Stunde. Jedes Artefakt wird geschrieben,
sobald es fertig ist.

**Datenschutz:** aus den GSR-Annotationen werden ausschliesslich
``track_id``, ``bbox_image``, Rolle und Team gelesen. ``player_id`` und
Trikotnummer bleiben ungelesen und erscheinen in keinem Artefakt (AR-5,
AD-3).

Die schweren Bibliotheken (cv2, torch, numpy, polars, supervision) werden
erst im Aufruf importiert (AD-6), nie beim Modul-Import.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
import time
from itertools import permutations
from pathlib import Path

from squadvector_core.vision import VisionConfig, VisionConfigError

# Klassen der Fragment-Dauer im Histogramm, in Sekunden. Feste Grenzen statt
# Quantile: das Histogramm soll ueber Laeufe hinweg vergleichbar bleiben.
DAUER_KLASSEN_S = (0.5, 1.0, 2.0, 5.0, 10.0, 30.0)

# Zahl der Entfernungs-Klassen des Reprojektions-Befunds (Dezile).
ENTFERNUNGS_KLASSEN = 10

TEAM_UNGEMESSEN = (
    "Die GSR-Annotationen des Segments tragen kein Team-Attribut. Die "
    "Trefferquote der Team-Zuordnung ist damit ungemessen und bleibt null. "
    "Sie wird ausdruecklich NICHT als 0 berichtet: 0 hiesse gemessen und "
    "immer falsch."
)


class MessbasisFehler(Exception):
    """Aufruf- oder Materialfehler der Messung (deutsche Klartext-Meldung)."""


# --- Ground-Truth mit Rolle und Team ----------------------------------------


def _attribute(roh) -> dict:
    """``attributes`` als Mapping, egal ob Mapping oder stringifiziertes Dict.

    Der GSR-Export des Referenzmaterials speichert das Feld als Python-Repr
    in einem String (dieselbe Eigenart wie bei ``lines``, siehe
    ``auswahl_gate._pitch_polygon``). Beide Formen kommen vor.
    """
    import ast

    if isinstance(roh, dict):
        return roh
    if isinstance(roh, str):
        try:
            gelesen = ast.literal_eval(roh)
        except (SyntaxError, ValueError):
            return {}
        return gelesen if isinstance(gelesen, dict) else {}
    return {}


def _gsr_akteure(
    gsr: Path, id_zu_frame: dict[str, int], skalierung: tuple[float, float]
) -> dict[int, list[dict]]:
    """Streamt ``annotations[]`` und liest Box, Rolle und Team je Instanz.

    Eigener Loader statt ``auswahl_gate._gsr_annotationen``: der liest
    bewusst nur ``track_id``, Box und Klasse, und ein Test pinnt genau
    diesen Feldsatz fest (AR-5). Befund 3 braucht zusaetzlich Rolle und Team.
    Gelesen werden weiterhin NUR diese Felder, ``player_id`` und
    Trikotnummer bleiben ungelesen.
    """
    import ijson

    from .auswahl_gate import GSR_BALL_ROLLEN, _gsr_box
    from .tracking import KLASSE_BALL, KLASSE_SPIELER

    sx, sy = skalierung
    nach_frame: dict[int, list[dict]] = {}
    with gsr.open("rb") as handle:
        for ann in ijson.items(handle, "annotations.item"):
            frame = id_zu_frame.get(str(ann.get("image_id")))
            if frame is None:
                continue
            kennung = ann.get("track_id")
            if kennung is None:
                continue
            box = _gsr_box(ann)
            if box is None:
                continue
            attribute = _attribute(ann.get("attributes"))
            rolle = str(attribute.get("role") or "").strip().lower() or None
            team = attribute.get("team")
            team = str(team).strip().lower() if isinstance(team, str) and team.strip() else None
            nach_frame.setdefault(frame, []).append(
                {
                    "track_id": str(kennung),
                    "klasse": KLASSE_BALL if rolle in GSR_BALL_ROLLEN else KLASSE_SPIELER,
                    "rolle": rolle,
                    "team": team,
                    "box": (box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy),
                }
            )
    if not nach_frame:
        raise MessbasisFehler(
            f"Zu den ersten {len(id_zu_frame)} Frames enthaelt {gsr.name} keine "
            "einzige verwertbare Annotation. Ohne Ground-Truth ist keiner der "
            "drei Befunde messbar."
        )
    return nach_frame


# --- Reine Auswertungen (ohne Video, direkt testbar) ------------------------


def _quantil(werte: list[float], anteil: float) -> float | None:
    """Empirisches Quantil ueber die naechstgelegene Ordnungsstatistik."""
    if not werte:
        return None
    sortiert = sorted(werte)
    stelle = max(0, min(len(sortiert) - 1, math.ceil(anteil * len(sortiert)) - 1))
    return float(sortiert[stelle])


def laeufe(folge: list[tuple[int, object]]) -> list[dict]:
    """Maximale Laeufe derselben Vorhersage-ID entlang eines GT-Tracks.

    ``folge`` ist Frame fuer Frame die zugeordnete Vorhersage-ID, ``None``
    heisst "in diesem Frame kein Treffer". Ein ``None`` bricht den Lauf, und
    eine Rueckkehr zur alten ID danach beginnt einen NEUEN Lauf: dazwischen
    ist unbekannt, was passiert ist, und das wird nicht ueberbrueckt.
    """
    gefunden: list[dict] = []
    vorher = None
    for frame, kennung in folge:
        if kennung is None:
            vorher = None
            continue
        if gefunden and vorher == kennung:
            gefunden[-1]["frame_bis"] = frame
            gefunden[-1]["frames"] += 1
        else:
            gefunden.append(
                {"track_id": kennung, "frame_von": frame, "frame_bis": frame, "frames": 1}
            )
        vorher = kennung
    return gefunden


def dauer_histogramm(sekunden: list[float]) -> list[dict]:
    """Verteilung der Fragment-Dauern ueber die festen Sekunden-Klassen."""
    grenzen = list(DAUER_KLASSEN_S)
    klassen = [
        {"von_s": 0.0 if i == 0 else grenzen[i - 1], "bis_s": grenze, "anzahl": 0}
        for i, grenze in enumerate(grenzen)
    ]
    klassen.append({"von_s": grenzen[-1], "bis_s": None, "anzahl": 0})
    for wert in sekunden:
        for klasse in klassen:
            if klasse["bis_s"] is None or wert < klasse["bis_s"]:
                klasse["anzahl"] += 1
                break
    return klassen


def entfernungs_klassen(paare: list[tuple[float, float]], klassen: int = ENTFERNUNGS_KLASSEN) -> list[dict]:
    """Fehler je Entfernungs-Klasse, Klassen als Dezile der Entfernungen.

    ``paare`` sind ``(entfernung_m, fehler_m)``. Dezile statt fester Meter-
    Grenzen: die Entfernungs-Spanne haengt am Material, feste Grenzen
    liessen Klassen leer und andere ueberfuellt.
    """
    sortiert = sorted(paare)
    if not sortiert:
        return []
    anzahl = len(sortiert)
    ergebnis: list[dict] = []
    for index in range(klassen):
        von = round(index * anzahl / klassen)
        bis = round((index + 1) * anzahl / klassen)
        gruppe = sortiert[von:bis]
        if not gruppe:
            continue
        fehler = [f for _, f in gruppe]
        ergebnis.append(
            {
                "entfernung_von_m": gruppe[0][0],
                "entfernung_bis_m": gruppe[-1][0],
                "anzahl": len(gruppe),
                "fehler_median_m": float(statistics.median(fehler)),
                "fehler_mittel_m": float(statistics.fmean(fehler)),
            }
        )
    return ergebnis


def team_trefferquote(instanzen: list[dict]) -> dict:
    """Trefferquote unserer Team-Labels gegen ``attributes.team`` der GSR.

    ``instanzen`` sind Zuordnungen mit ``gsr_team``, ``unser_team`` und
    ``rolle``. Unsere Labels (``a``/``b``) sind frei benannt: gewertet wird
    die BESSERE der beiden moeglichen Permutationen, und die gewaehlte
    Permutation steht im Ergebnis.

    Eine Instanz ohne unser Team (``null``, weil die Torso-Farbe zu weit vom
    naechsten Cluster lag) zaehlt NIE als Fehler. Sie steht getrennt als
    Anteil daneben (AR-11).

    Traegt keine Instanz ein GSR-Team, ist die Quote ``null`` mit
    ``status: "ungemessen"`` und deutschem Grund, nie 0.
    """
    bewertbar = [i for i in instanzen if i["gsr_team"] is not None]
    if not bewertbar:
        return {
            "status": "ungemessen",
            "grund": TEAM_UNGEMESSEN,
            "trefferquote": None,
            "zuordnung": None,
            "instanzen_gesamt": len(instanzen),
            "instanzen_mit_gsr_team": 0,
            "instanzen_mit_beiden_teams": 0,
            "ohne_unser_team_anteil": None,
            "je_rolle": {},
        }
    mit_beiden = [i for i in bewertbar if i["unser_team"] is not None]
    unsere = sorted({i["unser_team"] for i in mit_beiden})
    gsr = sorted({i["gsr_team"] for i in bewertbar})
    kandidaten = [
        dict(zip(unsere, folge)) for folge in permutations(gsr, len(unsere))
    ] or [{}]

    def treffer(zuordnung: dict) -> int:
        return sum(1 for i in mit_beiden if zuordnung.get(i["unser_team"]) == i["gsr_team"])

    beste = max(kandidaten, key=treffer)
    je_rolle: dict[str, dict] = {}
    for rolle in sorted({str(i["rolle"]) for i in bewertbar}):
        gruppe = [i for i in mit_beiden if str(i["rolle"]) == rolle]
        gezaehlt = sum(1 for i in gruppe if beste.get(i["unser_team"]) == i["gsr_team"])
        je_rolle[rolle] = {
            "instanzen_mit_gsr_team": sum(
                1 for i in bewertbar if str(i["rolle"]) == rolle
            ),
            "instanzen_mit_beiden_teams": len(gruppe),
            "trefferquote": (gezaehlt / len(gruppe)) if gruppe else None,
        }
    return {
        "status": "gemessen",
        "grund": None,
        "trefferquote": (treffer(beste) / len(mit_beiden)) if mit_beiden else None,
        "zuordnung": beste,
        "instanzen_gesamt": len(instanzen),
        "instanzen_mit_gsr_team": len(bewertbar),
        "instanzen_mit_beiden_teams": len(mit_beiden),
        "ohne_unser_team_anteil": (len(bewertbar) - len(mit_beiden)) / len(bewertbar),
        "je_rolle": je_rolle,
    }


# --- Bericht ----------------------------------------------------------------


def _zahl(wert, stellen: int = 3) -> str:
    return "—" if wert is None else f"{wert:.{stellen}f}"


def _kopf_zeilen(kopf: dict) -> list[str]:
    """Der gemeinsame Kopf jedes Artefakts (AR-22)."""
    return [
        f"Erzeugt: {kopf['lauf_utc']} · `squadvector-pipeline cv-messbasis`",
        "",
        "## Messbasis",
        "",
        f"- Video: `{kopf['segment']['video']}`",
        f"- GSR-Ground-Truth: `{kopf['segment']['gsr']}`",
        f"- Segment: {kopf['segment']['minuten']} min, "
        f"{kopf['segment']['frames']} Frames bei {kopf['segment']['fps']} fps",
        f"- Video-Auflösung: {kopf['segment']['video_aufloesung']}, "
        f"GSR-Auflösung: {kopf['segment']['gsr_aufloesung']}",
        f"- Angleichung der Auflösung: {kopf['segment']['angleichung']}",
        f"- Hardware: {kopf['hardware']['cpu'] or 'unbekannt'} "
        f"({kopf['hardware']['kerne']} Kerne), GPU "
        f"{kopf['hardware']['gpu'] or 'keine'}, Geraet {kopf['hardware']['geraet']}",
        "",
        "<details><summary>Parameterstand der beteiligten Config-Abschnitte</summary>",
        "",
        "```json",
        json.dumps(kopf["parameter"], ensure_ascii=False, indent=2),
        "```",
        "",
        "</details>",
        "",
    ]


def _markdown_fragmente(bericht: dict) -> str:
    werte = bericht["fragmentlaengen"]
    zeilen = [
        "# Befund 1: Fragmentlaengen der Spieler-Identitaeten",
        "",
        *_kopf_zeilen(bericht),
        f"Laufzeit dieses Befunds: {bericht['laufzeit_s']:.1f} s",
        "",
        "## Ergebnis",
        "",
        f"- Ground-Truth-Spieler-Tracks: {werte['gt_tracks']}",
        f"- Fragmente (maximale Laeufe derselben Vorhersage-ID): {werte['fragmente']}",
        f"- Frames mit Treffer: {werte['getroffene_frames']} von "
        f"{werte['gt_frame_instanzen']} GT-Frame-Instanzen",
        "",
        "| Kennzahl | Frames | Sekunden | Strecke (m) |",
        "|---|---|---|---|",
        f"| Median | {_zahl(werte['frames']['median'], 1)} | "
        f"{_zahl(werte['sekunden']['median'], 2)} | {_zahl(werte['strecke_m']['median'], 2)} |",
        f"| p90 | {_zahl(werte['frames']['p90'], 1)} | "
        f"{_zahl(werte['sekunden']['p90'], 2)} | {_zahl(werte['strecke_m']['p90'], 2)} |",
        f"| Maximum | {_zahl(werte['frames']['max'], 1)} | "
        f"{_zahl(werte['sekunden']['max'], 2)} | {_zahl(werte['strecke_m']['max'], 2)} |",
        "",
        "## Histogramm der Fragment-Dauer",
        "",
        "| Klasse | Fragmente |",
        "|---|---|",
    ]
    for klasse in werte["histogramm"]:
        grenze = "und mehr" if klasse["bis_s"] is None else f"bis {klasse['bis_s']:g} s"
        zeilen.append(f"| ab {klasse['von_s']:g} s {grenze} | {klasse['anzahl']} |")
    zeilen += [
        "",
        "> Die Strecke je Fragment ist im kanonischen Pitch-Frame gemessen, "
        "aus derselben Kette wie der Voll-Lauf (Kalibrierung, "
        "Kamerakompensation, Fusspunkt-Projektion). Sie ist die "
        "Feldkoordinaten-Haelfte des Befunds: wie weit eine Identitaet traegt, "
        "bevor sie wechselt.",
        "",
    ]
    return "\n".join(zeilen) + "\n"


def _markdown_reprojektion(bericht: dict) -> str:
    werte = bericht["reprojektion"]
    zeilen = [
        "# Befund 2: Reprojektionsfehler nach Entfernung",
        "",
        *_kopf_zeilen(bericht),
        f"Laufzeit dieses Befunds: {bericht['laufzeit_s']:.1f} s",
        "",
        "## Ergebnis",
        "",
        f"- Korrespondenzen: {werte['korrespondenzen']}",
        f"- Kamera-Standpunkt im Pitch-Frame (Projektion des unteren "
        f"Bildmittelpunkts {werte['kamera_bildpunkt_px']}, ungeklemmt): "
        f"x = {_zahl(werte['kamera_pitch_m'][0], 2)} m, "
        f"y = {_zahl(werte['kamera_pitch_m'][1], 2)} m",
        f"- Mittlerer Fehler ueber alle Korrespondenzen: "
        f"{_zahl(werte['fehler_mittel_m'])} m, Median {_zahl(werte['fehler_median_m'])} m",
        "",
        "| Entfernung von (m) | bis (m) | Korrespondenzen | Fehler Median (m) | Fehler Mittel (m) |",
        "|---|---|---|---|---|",
    ]
    for klasse in werte["klassen"]:
        zeilen.append(
            f"| {_zahl(klasse['entfernung_von_m'], 2)} | {_zahl(klasse['entfernung_bis_m'], 2)} | "
            f"{klasse['anzahl']} | {_zahl(klasse['fehler_median_m'])} | "
            f"{_zahl(klasse['fehler_mittel_m'])} |"
        )
    zeilen += [
        "",
        "> Gemessen wird UNGEKLEMMT. Das Klemmen von ``projiziere`` zoege "
        "einen groben Fehlfit auf den Feldrand und schoente die Guete. Der "
        "Kamera-Standpunkt ist gemessen, nicht angenommen: er ist die "
        "Pitch-Projektion des unteren Bildmittelpunkts aus derselben "
        "Kalibrierung.",
        "",
    ]
    return "\n".join(zeilen) + "\n"


def _markdown_team(bericht: dict) -> str:
    werte = bericht["team_zuordnung"]
    zeilen = [
        "# Befund 3: Team-Zuordnung gegen die GSR-Annotation",
        "",
        *_kopf_zeilen(bericht),
        f"Laufzeit dieses Befunds: {bericht['laufzeit_s']:.1f} s",
        "",
        "## Ergebnis",
        "",
        f"- Status: {werte['status']}",
    ]
    if werte["status"] == "ungemessen":
        zeilen += ["", f"> {werte['grund']}", ""]
        return "\n".join(zeilen) + "\n"
    zuordnung = ", ".join(f"{k} → {v}" for k, v in sorted(werte["zuordnung"].items()))
    zeilen += [
        f"- Gewaehlte Permutation unserer Labels: {zuordnung or 'keine'}",
        f"- Gesamt-Trefferquote: {_zahl(werte['trefferquote'])}",
        f"- Bewertete Zuordnungen: {werte['instanzen_mit_beiden_teams']} von "
        f"{werte['instanzen_mit_gsr_team']} mit GSR-Team",
        f"- Anteil ohne unser Team (null, nie als Fehler gezaehlt): "
        f"{_zahl(werte['ohne_unser_team_anteil'])}",
        "",
        "| GSR-Rolle | Trefferquote | bewertet | mit GSR-Team |",
        "|---|---|---|---|",
    ]
    for rolle, eintrag in werte["je_rolle"].items():
        zeilen.append(
            f"| {rolle} | {_zahl(eintrag['trefferquote'])} | "
            f"{eintrag['instanzen_mit_beiden_teams']} | {eintrag['instanzen_mit_gsr_team']} |"
        )
    zeilen += [
        "",
        "> Unsere Labels ``a`` und ``b`` sind frei benannt (k-Means ueber "
        "Torso-Farben). Gewertet wird die bessere der beiden Permutationen, "
        "die gewaehlte steht oben. Eine Detektion ohne unser Team zaehlt nie "
        "als Fehler, ihr Anteil steht getrennt daneben (AR-11).",
        "",
    ]
    return "\n".join(zeilen) + "\n"


def _schreibe(stamm: Path, schluessel: str, bericht: dict, markdown: str) -> tuple[Path, Path]:
    ziel = stamm.with_name(f"{stamm.name}-{schluessel}")
    md_pfad = ziel.with_suffix(".md")
    json_pfad = ziel.with_suffix(".json")
    md_pfad.parent.mkdir(parents=True, exist_ok=True)
    json_pfad.write_text(
        json.dumps(bericht, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    md_pfad.write_text(markdown, encoding="utf-8")
    return md_pfad, json_pfad


# --- Lauf -------------------------------------------------------------------


def _parameterstand(config: VisionConfig) -> dict:
    """Der volle Parameterstand der beteiligten Config-Abschnitte (AR-22)."""
    import dataclasses

    gate = config.auswahl_gate
    return {
        "tracking": dataclasses.asdict(config.tracking),
        "kalibrierung": dataclasses.asdict(config.kalibrierung),
        "aggregation": dataclasses.asdict(config.aggregation),
        "auswahl_gate": {
            "gewaehlt": gate.gewaehlt,
            "fusspunkt_radius_px": gate.fusspunkt_radius_px,
        },
    }


def run_messbasis(
    data_dir: Path,
    config: VisionConfig,
    *,
    video: Path,
    gsr: Path,
    minuten: float,
    ausgabe: Path,
) -> int:
    """Erzeugt die drei Befund-Artefakte gegen das Referenzsegment.

    Exit-Codes wie ``run_auswahl_gate``: 0 erfolgreich, 2 Aufruf- oder
    Materialfehler. Ein Materialfehler endet mit deutschem Klartext-Grund,
    nie mit einer geschaetzten Zahl.
    """
    import os

    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")  # VOR torch (E-9)
    import random

    import cv2
    import numpy as np
    import polars as pl
    import supervision as sv
    import torch

    from squadvector_core.jobs import utc_now_iso

    from .auswahl_gate import (
        AuswahlGateFehler,
        _fusspunkt,
        _gsr_bilder,
        _hardware,
        _im_polygon,
        _pitch_polygon,
        _zuordnen_fusspunkt,
        angleichung,
    )
    from .heuristik_gate import HeuristikGateFehler, _tracks_aus_video
    from .kalibrierung import (
        KalibrierungFehlt,
        _projiziere,
        fitte_homographie,
        fitte_segmente,
        sammle_linienpunkte,
    )
    from .kamerabewegung import schaetze_drift
    from .kennzahlen import positionen as berechne_positionen
    from .preflight import VideoUnlesbar
    from .tracking import KLASSE_SPIELER, ModellFehlt

    seed = config.tracking.seed
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True

    stamm = ausgabe.parent / ausgabe.name.removesuffix(".md").removesuffix(".json")
    fehlerarten = (
        MessbasisFehler,
        AuswahlGateFehler,
        HeuristikGateFehler,
        KalibrierungFehlt,
        VideoUnlesbar,
        ModellFehlt,
        VisionConfigError,
    )
    try:
        if not video.is_file():
            raise MessbasisFehler(f"Das Video {video} existiert nicht.")
        if not gsr.is_file():
            raise MessbasisFehler(f"Die GSR-Datei {gsr} existiert nicht.")

        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise MessbasisFehler(f"Das Video {video} laesst sich nicht oeffnen.")
        try:
            video_breite = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            video_hoehe = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        finally:
            capture.release()
        if fps <= 0:
            raise MessbasisFehler(
                f"Das Video {video.name} nennt keine Bildrate. Ohne sie laesst "
                "sich weder das Segment abgrenzen noch eine Fragment-Dauer in "
                "Sekunden bilden."
            )
        frames = int(round(minuten * 60.0 * fps))
        if gesamt > 0:
            frames = min(frames, gesamt)
        if frames <= 0:
            raise MessbasisFehler("Das Segment umfasst null Frames.")

        id_zu_frame, gsr_breite, gsr_hoehe = _gsr_bilder(gsr, frames)
        frames = min(frames, len(id_zu_frame))
        sx, sy, angleichung_text = angleichung(
            gsr_breite, gsr_hoehe, video_breite, video_hoehe
        )
        gt_frames = _gsr_akteure(gsr, id_zu_frame, (sx, sy))
        ring = _pitch_polygon(gsr, id_zu_frame, (sx, sy), gsr_breite, gsr_hoehe)
        polygon = np.array(ring, dtype=np.float32)
        gt_roh = sum(len(v) for v in gt_frames.values())
        gt_frames = {
            nummer: [
                eintrag
                for eintrag in eintraege
                if _im_polygon(polygon, *_fusspunkt(eintrag["box"]), cv2)
            ]
            for nummer, eintraege in gt_frames.items()
        }
        gt_feld = sum(len(v) for v in gt_frames.values())

        kopf = {
            "lauf_utc": utc_now_iso(),
            "segment": {
                "video": str(video),
                "gsr": str(gsr),
                "minuten": minuten,
                "frames": frames,
                "fps": fps,
                "dauer_s": frames / fps,
                "video_aufloesung": f"{video_breite}x{video_hoehe}",
                "gsr_aufloesung": f"{gsr_breite}x{gsr_hoehe}",
                "angleichung": angleichung_text,
                "skalierung": {"x": sx, "y": sy},
                "gt_instanzen_roh": gt_roh,
                "gt_instanzen_im_feld": gt_feld,
            },
            "hardware": _hardware(torch),
            "parameter": _parameterstand(config),
        }

        # --- Befund 2 zuerst: keine Detektion noetig, in Minuten fertig -----
        beginn = time.monotonic()
        linienpunkte, linien_bilanz = sammle_linienpunkte(video, config, cv2, np)
        homographie, korrespondenzen = fitte_homographie(linienpunkte, config, cv2, np)
        kalibrierung = fitte_segmente(korrespondenzen, homographie, config, cv2, np)
        bildpunkte = [k[0] for k in korrespondenzen]
        soll = np.asarray([k[1] for k in korrespondenzen], dtype="float64")
        ist = _projiziere(bildpunkte, kalibrierung, np, klemmen=False)
        fehler = np.hypot(ist[:, 0] - soll[:, 0], ist[:, 1] - soll[:, 1])
        kamera_px = (video_breite / 2.0, float(video_hoehe))
        kamera = _projiziere([kamera_px], kalibrierung, np, klemmen=False)[0]
        entfernung = np.hypot(soll[:, 0] - kamera[0], soll[:, 1] - kamera[1])
        endlich = np.isfinite(fehler) & np.isfinite(entfernung)
        paare = [
            (float(e), float(f))
            for e, f in zip(entfernung[endlich], fehler[endlich])
        ]
        bericht_zwei = {
            **kopf,
            "befund": "reprojektion-nach-entfernung",
            "laufzeit_s": time.monotonic() - beginn,
            "reprojektion": {
                "korrespondenzen": len(korrespondenzen),
                "linien_bilanz": linien_bilanz,
                "kamera_bildpunkt_px": list(kamera_px),
                "kamera_pitch_m": [float(kamera[0]), float(kamera[1])],
                "fehler_mittel_m": (
                    float(statistics.fmean([f for _, f in paare])) if paare else None
                ),
                "fehler_median_m": (
                    float(statistics.median([f for _, f in paare])) if paare else None
                ),
                "klassen": entfernungs_klassen(paare),
                "paare_entfernung_fehler_m": paare,
            },
        }
        md_zwei, json_zwei = _schreibe(
            stamm,
            "reprojektion-nach-entfernung",
            bericht_zwei,
            _markdown_reprojektion(bericht_zwei),
        )
        print(f"Befund 2 geschrieben: {md_zwei} und {json_zwei}", flush=True)

        # --- Ein Detektions- und Tracking-Durchlauf fuer Befund 1 und 3 -----
        beginn = time.monotonic()
        tracks, verarbeitet, _ = _tracks_aus_video(
            data_dir, config, video, frames, cv2, np, pl, torch, sv
        )
        referenz_frame = verarbeitet[len(verarbeitet) // 2] if verarbeitet else 0
        drift = schaetze_drift(video, referenz_frame, config, cv2, np)
        positionen = berechne_positionen(tracks, kalibrierung, drift, config, np, pl)
        punkte = {
            (zeile["track_id"], zeile["frame"]): (zeile["x_m"], zeile["y_m"])
            for zeile in positionen.select("track_id", "frame", "x_m", "y_m").iter_rows(
                named=True
            )
        }

        vorhersage: dict[int, list[dict]] = {}
        for zeile in tracks.iter_rows(named=True):
            vorhersage.setdefault(zeile["frame"], []).append(
                {
                    "track_id": zeile["track_id"],
                    "klasse": zeile["klasse"],
                    "team": zeile["team"],
                    "konfidenz": zeile["konfidenz"],
                    "box": (
                        zeile["bbox_x"],
                        zeile["bbox_y"],
                        zeile["bbox_x"] + zeile["bbox_w"],
                        zeile["bbox_y"] + zeile["bbox_h"],
                    ),
                }
            )

        radius = float(config.auswahl_gate.fusspunkt_radius_px)
        verlauf: dict[str, list[tuple[int, object]]] = {}
        team_instanzen: list[dict] = []
        for nummer in sorted(set(gt_frames) | set(vorhersage)):
            wahr = [g for g in gt_frames.get(nummer, ()) if g["klasse"] == KLASSE_SPIELER]
            geschaetzt = [
                p for p in vorhersage.get(nummer, ()) if p["klasse"] == KLASSE_SPIELER
            ]
            paarung = _zuordnen_fusspunkt(wahr, geschaetzt, radius)
            gt_zu_pred = {gi: pi for pi, gi in paarung.items()}
            for gi, eintrag in enumerate(wahr):
                pi = gt_zu_pred.get(gi)
                verlauf.setdefault(eintrag["track_id"], []).append(
                    (nummer, geschaetzt[pi]["track_id"] if pi is not None else None)
                )
                if pi is None:
                    continue
                team_instanzen.append(
                    {
                        "gsr_team": eintrag["team"],
                        "unser_team": geschaetzt[pi]["team"],
                        "rolle": eintrag["rolle"],
                    }
                )

        alle_laeufe: list[dict] = []
        for gt_track, folge in verlauf.items():
            for lauf in laeufe(folge):
                lauf["gt_track_id"] = gt_track
                lauf["sekunden"] = lauf["frames"] / fps
                lauf["strecke_m"] = _fragment_strecke(
                    punkte, lauf["track_id"], lauf["frame_von"], lauf["frame_bis"]
                )
                alle_laeufe.append(lauf)
        frames_werte = [float(lauf["frames"]) for lauf in alle_laeufe]
        sekunden_werte = [lauf["sekunden"] for lauf in alle_laeufe]
        strecken = [lauf["strecke_m"] for lauf in alle_laeufe]
        bericht_eins = {
            **kopf,
            "befund": "fragmentlaengen",
            "laufzeit_s": time.monotonic() - beginn,
            "fragmentlaengen": {
                "gt_tracks": len(verlauf),
                "gt_frame_instanzen": sum(len(f) for f in verlauf.values()),
                "getroffene_frames": sum(
                    1 for f in verlauf.values() for _, k in f if k is not None
                ),
                "fragmente": len(alle_laeufe),
                "frames": _spanne(frames_werte),
                "sekunden": _spanne(sekunden_werte),
                "strecke_m": _spanne(strecken),
                "histogramm": dauer_histogramm(sekunden_werte),
                "je_fragment": [
                    {
                        "gt_track_id": lauf["gt_track_id"],
                        "vorhersage_track_id": lauf["track_id"],
                        "frame_von": lauf["frame_von"],
                        "frame_bis": lauf["frame_bis"],
                        "frames": lauf["frames"],
                        "sekunden": lauf["sekunden"],
                        "strecke_m": lauf["strecke_m"],
                    }
                    for lauf in alle_laeufe
                ],
            },
        }
        md_eins, json_eins = _schreibe(
            stamm, "fragmentlaengen", bericht_eins, _markdown_fragmente(bericht_eins)
        )
        print(f"Befund 1 geschrieben: {md_eins} und {json_eins}", flush=True)

        bericht_drei = {
            **kopf,
            "befund": "team-zuordnung",
            "laufzeit_s": time.monotonic() - beginn,
            "team_zuordnung": team_trefferquote(team_instanzen),
        }
        md_drei, json_drei = _schreibe(
            stamm, "team-zuordnung", bericht_drei, _markdown_team(bericht_drei)
        )
        print(f"Befund 3 geschrieben: {md_drei} und {json_drei}", flush=True)
    except fehlerarten as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, cv2.error) as exc:
        print(f"Messbasis fehlgeschlagen: {exc}", file=sys.stderr)
        return 2
    return 0


def _fragment_strecke(punkte: dict, track_id, frame_von: int, frame_bis: int) -> float:
    """Im Pitch-Frame zurueckgelegte Strecke eines Fragments, in Metern.

    Gerechnet wird ueber die tatsaechlich vorhandenen Positionen des
    Vorhersage-Tracks im Fragment-Fenster. Fehlt ein Frame (NaN-Projektion,
    in ``positionen`` verworfen), wird er uebersprungen und nicht ersetzt.
    """
    folge = [
        punkte[(track_id, nummer)]
        for nummer in range(frame_von, frame_bis + 1)
        if (track_id, nummer) in punkte
    ]
    return float(sum(math.dist(a, b) for a, b in zip(folge, folge[1:])))


def _spanne(werte: list[float]) -> dict:
    """Median, p90 und Maximum einer Werteliste, null ohne Werte (AR-11)."""
    return {
        "median": float(statistics.median(werte)) if werte else None,
        "p90": _quantil(werte, 0.9),
        "max": float(max(werte)) if werte else None,
        "anzahl": len(werte),
    }
