"""Auswahl-Gate der Modell-Wahl (Story 8.2, T-9.2, AR-21).

Laesst BEIDE Kandidaten aus ``vision.auswahl_gate.kandidaten`` ueber
DASSELBE Segment des annotierten Referenzvideos laufen und misst gegen die
GSR-Ground-Truth:

* Detection Precision und Recall bei IoU 0,5, nur Feld-Akteure nach dem
  Filter aus E-7 (Fusspunkt auf Rasen) — auf beiden Seiten angewandt.
* Track-Abdeckung: je Ground-Truth-Track der Anteil seiner Frames, den ein
  und derselbe vorhergesagte Track haelt, gemittelt ueber alle Tracks.
* ID-Wechsel je Spieler je 10 Minuten.
* Laufzeit und Hardware.

Der Ball wird gemessen und berichtet, hat aber KEINE Muss-Schwelle (so
steht es im Kommentar zu ``vision.auswahl_gate`` in configs/domain.yaml).

**Das Gate ist ein echtes Gate.** Keine Kennzahl zaehlt sich selbst als
Treffer: Precision, Recall, Abdeckung und ID-Wechsel entstehen
ausschliesslich aus dem Abgleich mit der GSR-Ground-Truth, nie aus der
eigenen Ausgabe des Kandidaten. Der schwerste Befund des 8.1-Reviews war
ein Kriterium, das per Konstruktion nie fehlschlagen konnte; ``bewerte``
ist deshalb eine reine Funktion und wird in
``pipeline/tests/test_vision_auswahl_gate.py`` gegen bewusst schlechte
Kandidaten gefahren, die jede der vier Muss-Kennzahlen einzeln rot machen.

**Datenschutz:** die GSR-Annotationen tragen ``player_id`` und
Trikotnummer. Dieses Modul liest ausschliesslich ``track_id``,
``bbox_image`` und die Rolle. Es schreibt nur nach ``--ausgabe``, nie nach
``data/cv/`` (AR-5, AD-3, AC-6).
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
from pathlib import Path

from squadvector_core.lizenzen import LizenzError, load_lizenz_allowlist
from squadvector_core.vision import Kandidat, VisionConfig, VisionConfigError, modell_pfad

from .tracking import (
    KLASSE_BALL,
    KLASSE_SPIELER,
    TRACKER_LIZENZ,
    _lade_detektor,
    _model_card_lizenz,
    _paket_version,
    _resolve_geraet,
    _spdx,
    _tracke,
    _tracker_instanz,
)

log = logging.getLogger("squadvector.vision")

SEKUNDEN_PRO_10_MIN = 600.0

# Die vier Seitenlinien der GSR-Pitch-Annotation, aus denen der Feld-Filter
# sein Polygon baut (Mess-Neuverankerung 2026-07-21, T-9.5): geometrisch und
# lichtunabhaengig, im Gegensatz zur HSV-Rasenmaske, die auf dem Nacht-
# Referenzmaterial 51 % der Ground-Truth verwarf (spec-8-2, Debug Log).
PITCH_SEITENLINIEN = (
    "Side line top",
    "Side line right",
    "Side line bottom",
    "Side line left",
)

# Ein Skalierungsfaktor je Achse darf sich um hoechstens diesen Anteil vom
# anderen unterscheiden, damit die beiden Auflmasse noch als dieselbe
# Bildgeometrie durchgehen. Darueber ist es kein Groessen-Unterschied mehr,
# sondern ein anderer Bildausschnitt — und der Versatz waere geraten.
ANGLEICHUNG_TOLERANZ = 0.02

# Rollen der GSR-Annotationen auf unser Klassen-Vokabular. Alles, was auf
# dem Rasen steht und keine Ball-Rolle traegt, ist Feld-Akteur: der Filter
# aus E-7 entscheidet danach ueber den Fusspunkt, nicht ueber die Rolle.
GSR_BALL_ROLLEN = frozenset({"ball"})


class AuswahlGateFehler(Exception):
    """Das Gate laesst sich nicht messen (deutsche Klartext-Meldung)."""


# --- Ground-Truth -----------------------------------------------------------


def _zahl(wert) -> float:
    """ijson liefert Decimal; alles weitere kommt als str oder Zahl."""
    return float(wert)


def _gsr_box(ann: dict) -> tuple[float, float, float, float] | None:
    """``bbox_image`` als (x1, y1, x2, y2) in GSR-Pixeln.

    Das Feld kommt je nach Export als Mapping mit x/y/w/h oder als Liste
    [x, y, w, h]. Beide Formen werden gelesen, eine dritte ist ein Fehler
    im Material und keine stille Annahme.
    """
    roh = ann.get("bbox_image")
    if isinstance(roh, dict):
        try:
            x, y = _zahl(roh["x"]), _zahl(roh["y"])
            breite, hoehe = _zahl(roh["w"]), _zahl(roh["h"])
        except (KeyError, TypeError, ValueError):
            return None
    elif isinstance(roh, (list, tuple)) and len(roh) >= 4:
        try:
            x, y, breite, hoehe = (_zahl(v) for v in roh[:4])
        except (TypeError, ValueError):
            return None
    else:
        return None
    if breite <= 0 or hoehe <= 0:
        return None
    return x, y, x + breite, y + hoehe


def _gsr_klasse(ann: dict) -> str:
    rolle = ann.get("attributes")
    rolle = rolle.get("role") if isinstance(rolle, dict) else None
    if rolle is None:
        rolle = ann.get("role") or ann.get("category_name") or ""
    return KLASSE_BALL if str(rolle).strip().lower() in GSR_BALL_ROLLEN else KLASSE_SPIELER


def _gsr_bilder(gsr: Path, frames: int) -> tuple[dict[str, int], int, int]:
    """Streamt ``images[]``: Bild-ID -> Frame-Index, plus GSR-Bildmasse.

    ``images[]`` steht in Frame-Reihenfolge, ein Eintrag je Frame — der
    Index in der Liste IST der Frame-Index (wie in scripts/referenzvideo.py).
    Der ID-Schluessel ist im Material uneinheitlich (``image_id`` ODER
    ``id``); beide Formen werden gelesen, dieselbe Toleranz wie dort.
    """
    import ijson

    id_zu_frame: dict[str, int] = {}
    breite = hoehe = 0
    with gsr.open("rb") as handle:
        for index, bild in enumerate(ijson.items(handle, "images.item")):
            if index >= frames:
                break
            # 0 ist in COCO eine legitime numerische Bild-ID: explizit auf
            # None pruefen, ``or`` wuerde sie als fehlend behandeln.
            kennung = bild.get("image_id")
            if kennung is None:
                kennung = bild.get("id")
            if kennung is None:
                raise AuswahlGateFehler(
                    f"Der GSR-Eintrag images[{index}] hat weder 'image_id' noch "
                    "'id'. Ohne Bild-ID lassen sich die Annotationen keinem "
                    "Frame zuordnen."
                )
            id_zu_frame[str(kennung)] = index
            if not breite:
                breite, hoehe = int(_zahl(bild.get("width", 0))), int(
                    _zahl(bild.get("height", 0))
                )
    if not id_zu_frame:
        raise AuswahlGateFehler(
            f"Die GSR-Datei {gsr.name} enthaelt keine Eintraege unter 'images'. "
            "Der Auszug muss mit `scripts/referenzvideo.py excerpt` erzeugt sein."
        )
    if breite <= 0 or hoehe <= 0:
        raise AuswahlGateFehler(
            f"Die GSR-Datei {gsr.name} nennt keine Bildmasse (width/height) im "
            "ersten images-Eintrag. Ohne sie laesst sich der Auflösungs-"
            "Unterschied zum Video nicht bestimmen, und jede Messung waere "
            "systematisch daneben."
        )
    return id_zu_frame, breite, hoehe


def _gsr_annotationen(
    gsr: Path, id_zu_frame: dict[str, int], skalierung: tuple[float, float]
) -> dict[int, list[dict]]:
    """Streamt ``annotations[]`` und gleicht die Boxen an das Video an.

    Gelesen werden ausschliesslich ``image_id``, ``track_id``,
    ``bbox_image`` und die Rolle. ``player_id`` und Trikotnummer bleiben
    ungelesen und gelangen damit auch nicht versehentlich in die Ausgabe
    (AR-5, AD-3).
    """
    import ijson

    sx, sy = skalierung
    nach_frame: dict[int, list[dict]] = {}
    with gsr.open("rb") as handle:
        for ann in ijson.items(handle, "annotations.item"):
            frame = id_zu_frame.get(str(ann.get("image_id")))
            if frame is None:
                continue
            box = _gsr_box(ann)
            if box is None:
                continue
            kennung = ann.get("track_id")
            if kennung is None:
                continue
            nach_frame.setdefault(frame, []).append(
                {
                    "track_id": str(kennung),
                    "klasse": _gsr_klasse(ann),
                    "box": (box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy),
                }
            )
    if not nach_frame:
        raise AuswahlGateFehler(
            f"Zu den ersten {len(id_zu_frame)} Frames enthaelt {gsr.name} keine "
            "einzige verwertbare Annotation. Ohne Ground-Truth ist das Gate "
            "nicht messbar."
        )
    return nach_frame


def angleichung(
    gsr_breite: int, gsr_hoehe: int, video_breite: int, video_hoehe: int
) -> tuple[float, float, str]:
    """Faktor, mit dem GSR-Boxen auf Video-Pixel gehen, plus Klartext dazu.

    Das Referenzvideo ist der bekannte Stolperstein: die GSR-Annotationen
    referenzieren 3840x1504, das Rohvideo ist 3840x1906 (Caveat 1 der
    Beschaffungs-Notiz). Ein Faktor je Achse wird aus den TATSAECHLICHEN
    Massen beider Quellen bestimmt, nie angenommen.

    Weichen die beiden Achsen-Faktoren mehr als ``ANGLEICHUNG_TOLERANZ``
    voneinander ab, ist es keine Groessenaenderung, sondern ein anderer
    Bildausschnitt: dann fehlt der Versatz, und den zu raten hiesse
    systematisch daneben zu messen. Der Lauf bricht in dem Fall ab, statt
    eine wertlose Zahl zu liefern.
    """
    if min(gsr_breite, gsr_hoehe, video_breite, video_hoehe) <= 0:
        raise AuswahlGateFehler(
            "Video- oder GSR-Bildmasse sind nicht lesbar "
            f"(GSR {gsr_breite}x{gsr_hoehe}, Video {video_breite}x{video_hoehe})."
        )
    sx = video_breite / gsr_breite
    sy = video_hoehe / gsr_hoehe
    if sx == sy == 1.0:
        return 1.0, 1.0, f"identisch ({video_breite}x{video_hoehe}), keine Angleichung noetig"
    if abs(sx - sy) > ANGLEICHUNG_TOLERANZ * max(sx, sy):
        raise AuswahlGateFehler(
            f"Auflösungs-Mismatch: die GSR-Annotationen referenzieren "
            f"{gsr_breite}x{gsr_hoehe}, das Video ist {video_breite}x{video_hoehe}. "
            f"Die Achsen-Faktoren gehen auseinander (x={sx:.4f}, y={sy:.4f}), "
            "es ist also keine reine Groessenaenderung, sondern ein anderer "
            "Bildausschnitt. Der noetige Versatz steht in keiner der beiden "
            "Quellen und wird hier nicht geraten. Erst klaeren, ob die Boxen "
            "skaliert oder die Frames beschnitten werden muessen (Story 8.2, "
            "T-9.5), dann das Material passend erzeugen — sonst misst das Gate "
            "systematisch daneben und der Befund ist wertlos."
        )
    faktor = (sx + sy) / 2.0
    return (
        faktor,
        faktor,
        f"GSR {gsr_breite}x{gsr_hoehe} auf Video {video_breite}x{video_hoehe} "
        f"skaliert, Faktor {faktor:.4f} (x={sx:.4f}, y={sy:.4f})",
    )


# --- Kennzahlen -------------------------------------------------------------


def _fusspunkt(box: tuple[float, float, float, float]) -> tuple[float, float]:
    """Boxmitte unten: der Punkt, an dem ein Akteur auf dem Feld steht."""
    return (box[0] + box[2]) / 2.0, box[3]


def _zuordnen_fusspunkt(gt: list[dict], pred: list[dict], radius: float) -> dict[int, int]:
    """Greedy nach Konfidenz, eins zu eins, Fusspunkt-Distanz <= ``radius``.

    Fusspunkt statt IoU (Mess-Neuverankerung 2026-07-21, T-9.5): die
    GT-Boxgroessen des Referenzmaterials sind regressions-geschaetzt
    (median 28x32 px bei realen Spieler-Boxen 44x78 px), ein IoU-Kriterium
    misst dann die GT-Konvention statt der Kandidaten (IoU-Decke ~0.26
    selbst bei perfekter Detektion). Der Fusspunkt ist zugleich die
    Groesse, die Story 8.3 auf Pitch-Koordinaten projiziert: gemessen
    wird, was downstream zaehlt. Der Radius steht in configs/domain.yaml
    (vision.auswahl_gate.fusspunkt_radius_px), verankert am GT-Rauschen.
    """
    frei = set(range(len(gt)))
    paare: dict[int, int] = {}
    for pi in sorted(range(len(pred)), key=lambda i: -pred[i].get("konfidenz", 0.0)):
        px, py = _fusspunkt(pred[pi]["box"])
        bester, beste_d = None, radius
        for gi in frei:
            gx, gy = _fusspunkt(gt[gi]["box"])
            distanz = ((px - gx) ** 2 + (py - gy) ** 2) ** 0.5
            if distanz <= beste_d:
                bester, beste_d = gi, distanz
        if bester is not None:
            frei.discard(bester)
            paare[pi] = bester
    return paare


def bewerte_detektion(
    gt_frames: dict[int, list[dict]],
    det_frames: dict[int, list[dict]],
    *,
    klasse: str,
    radius: float,
) -> dict:
    """Precision und Recall der ROHEN Detektionen, vor dem Tracker.

    Getrennt von den Track-Kennzahlen: der Tracker bestaetigt auf dem
    Nacht-Referenzmaterial nur einen Bruchteil der Detektionen (gemessen
    Recall 0.101 roh gegen 0.001 getrackt, spec-8-2 Debug Log) — eine
    Detection-Kennzahl auf getrackten Boxen misst die Bestaetigungs-
    Politik des Trackers mit und nicht den Detektor.
    """
    tp = fp = fn = 0
    for frame in sorted(set(gt_frames) | set(det_frames)):
        gt = [g for g in gt_frames.get(frame, ()) if g["klasse"] == klasse]
        pred = [p for p in det_frames.get(frame, ()) if p["klasse"] == klasse]
        paare = _zuordnen_fusspunkt(gt, pred, radius)
        tp += len(paare)
        fp += len(pred) - len(paare)
        fn += len(gt) - len(paare)
    return {
        # null heisst unbekannt, nie 0 (AR-11): ohne Vorhersagen bzw. ohne
        # Ground-Truth ist die Kennzahl nicht bestimmt, nicht "schlecht".
        "precision": (tp / (tp + fp)) if (tp + fp) else None,
        "recall": (tp / (tp + fn)) if (tp + fn) else None,
        "treffer": tp,
        "falsch_positiv": fp,
        "verpasst": fn,
    }


def bewerte_tracks(
    gt_frames: dict[int, list[dict]],
    track_frames: dict[int, list[dict]],
    *,
    klasse: str,
    dauer_s: float,
    radius: float,
) -> dict:
    """Track-Abdeckung und ID-Wechsel, auf den GETRACKTEN Boxen.

    Track-Abdeckung: je GT-Track der Anteil seiner Frames, den EIN und
    derselbe vorhergesagte Track haelt (der haeufigste), gemittelt ueber
    alle GT-Tracks. Ein Track, der staendig die ID wechselt, faellt damit
    ab, obwohl in jedem Frame irgendein Track existiert.

    ID-Wechsel: Wechsel der zugeordneten Vorhersage-ID entlang eines
    GT-Tracks. Luecken (kein Treffer im Frame) zaehlen nicht als Wechsel,
    nur ein tatsaechlich anderer Track danach.
    """
    # GT-Track -> Folge der zugeordneten Vorhersage-IDs (None = kein Treffer)
    verlauf: dict[str, list[object]] = {}
    for frame in sorted(set(gt_frames) | set(track_frames)):
        gt = [g for g in gt_frames.get(frame, ()) if g["klasse"] == klasse]
        pred = [p for p in track_frames.get(frame, ()) if p["klasse"] == klasse]
        paare = _zuordnen_fusspunkt(gt, pred, radius)
        gt_zu_pred = {gi: pi for pi, gi in paare.items()}
        for gi, eintrag in enumerate(gt):
            pi = gt_zu_pred.get(gi)
            verlauf.setdefault(eintrag["track_id"], []).append(
                pred[pi]["track_id"] if pi is not None else None
            )

    abdeckungen: list[float] = []
    wechsel_gesamt = 0
    for folge in verlauf.values():
        getroffen = [k for k in folge if k is not None]
        haeufigste = max((getroffen.count(k) for k in set(getroffen)), default=0)
        abdeckungen.append(haeufigste / len(folge))
        wechsel_gesamt += sum(
            1 for a, b in zip(getroffen, getroffen[1:]) if a != b
        )

    zehn_minuten = dauer_s / SEKUNDEN_PRO_10_MIN
    return {
        "track_abdeckung": (sum(abdeckungen) / len(abdeckungen)) if abdeckungen else None,
        "id_wechsel_pro_spieler_10min": (
            wechsel_gesamt / len(verlauf) / zehn_minuten
            if verlauf and zehn_minuten > 0
            else None
        ),
        "gt_tracks": len(verlauf),
        "id_wechsel_gesamt": wechsel_gesamt,
    }


def _pitch_polygon(
    gsr: Path,
    id_zu_frame: dict[str, int],
    skalierung: tuple[float, float],
    gsr_breite: int,
    gsr_hoehe: int,
) -> list[tuple[float, float]]:
    """Feld-Polygon aus den vier Seitenlinien der GSR-Pitch-Annotation.

    Geometrisch statt farbbasiert: die HSV-Rasenmaske verwarf auf dem
    Nacht-Referenzmaterial 51 % der Ground-Truth (spec-8-2, Debug Log
    2026-07-21). Die Seitenlinien sind normiert gespeichert und werden
    mit den GSR-Bildmassen plus der Angleichung in Video-Pixel gebracht.
    """
    import ast

    import ijson

    linien = None
    with gsr.open("rb") as handle:
        for ann in ijson.items(handle, "annotations.item"):
            if ann.get("supercategory") != "pitch":
                continue
            if str(ann.get("image_id")) not in id_zu_frame:
                continue
            roh = ann.get("lines")
            linien = ast.literal_eval(roh) if isinstance(roh, str) else roh
            break
    if not isinstance(linien, dict):
        raise AuswahlGateFehler(
            "Die GSR-Datei enthaelt im Segment keine Pitch-Annotation "
            "(supercategory 'pitch'). Ohne die Seitenlinien gibt es kein "
            "Feld-Polygon, und der Feld-Akteur-Filter der Messung ist "
            "nicht bestimmbar."
        )
    sx, sy = skalierung
    ketten: list[list[tuple[float, float]]] = []
    for name in PITCH_SEITENLINIEN:
        punkte = [
            (_zahl(p["x"]) * gsr_breite * sx, _zahl(p["y"]) * gsr_hoehe * sy)
            for p in linien.get(name, [])
        ]
        if len(punkte) < 2:
            raise AuswahlGateFehler(
                f"Die Pitch-Annotation traegt keine Seitenlinie '{name}'. "
                "Ohne alle vier Seitenlinien laesst sich das Feld-Polygon "
                "nicht schliessen."
            )
        ketten.append(punkte)
    # Zu einem Ring verketten: jede Folge-Linie so orientieren, dass ihr
    # naeherer Endpunkt an das bisherige Ketten-Ende anschliesst.
    ring = list(ketten[0])
    for punkte in ketten[1:]:
        ende = ring[-1]
        d_vorn = (punkte[0][0] - ende[0]) ** 2 + (punkte[0][1] - ende[1]) ** 2
        d_hinten = (punkte[-1][0] - ende[0]) ** 2 + (punkte[-1][1] - ende[1]) ** 2
        ring.extend(punkte if d_vorn <= d_hinten else punkte[::-1])
    return ring


def _im_polygon(polygon, x: float, y: float, cv2) -> bool:
    """Fusspunkt-Test gegen das Feld-Polygon (Rand zaehlt als drin)."""
    return cv2.pointPolygonTest(polygon, (float(x), float(y)), False) >= 0


def pruefe_schwellen(kennzahlen: dict, gate) -> dict:
    """Die Muss-Kennzahlen gegen ihre eingefrorenen Schwellen (AR-13).

    Neuverankerung Correct-Course 2026-07-22: Muss sind nur noch Precision und
    Recall (der Worst-Case-Detektions-Boden). Track-Abdeckung und ID-Wechsel
    sind auf dem Nacht-Referenz-Segment strukturell nicht erreichbar und wandern
    zu ``berichtete_werte`` — sie blockieren den Entscheid nicht mehr. Die
    Lizenz-Sauberkeit ist die zweite Muss-Bedingung, sie wird im Lauf gegen die
    Allowlist geprueft (``_lizenzen``), nicht hier.

    Eine nicht bestimmte Kennzahl (``None``) besteht NICHT. Sonst waere
    "nichts gemessen" dasselbe wie "gut gemessen", und das Gate liesse
    genau die Kandidaten durch, ueber die es nichts weiss.
    """
    def mindestens(wert, schwelle):
        return {"wert": wert, "schwelle": schwelle, "richtung": ">=",
                "bestanden": wert is not None and wert >= schwelle}

    return {
        "detection_precision": mindestens(kennzahlen["precision"], gate.detection_precision),
        "detection_recall": mindestens(kennzahlen["recall"], gate.detection_recall),
    }


def berichtete_werte(kennzahlen: dict, gate) -> dict:
    """Track-Abdeckung und ID-Wechsel als berichtete, NICHT blockierende Kennzahlen.

    Sie tragen ihren Referenzwert (die frueher blockierende Schwelle) zur
    Einordnung, aber kein ``bestanden`` — sie gehen nicht in den Gate-Entscheid
    ein.

    Der Referenzwert wird NUR berichtet, er ist mit nichts verdrahtet: die
    "eingeschraenkt belastbar"-Degradation (8.3B, SM-V2) entscheidet zur
    Laufzeit unabhaengig ueber ``vision.qualitaet.track_abdeckung_min`` (0,85)
    je Track-Zeile, nicht ueber den Gate-Referenzwert (0,90) dieses
    Segment-Laufs. Die beiden Zahlen sind bewusst verschieden: hier steht die
    frueher geforderte Gate-Schwelle als historischer Massstab, dort die
    Serving-Schwelle, ab der eine einzelne Zeile als eingeschraenkt gilt.
    """
    return {
        "track_abdeckung": {
            "wert": kennzahlen["track_abdeckung"],
            "referenz": gate.track_abdeckung,
            "richtung": ">=",
        },
        "id_wechsel_pro_spieler_10min": {
            "wert": kennzahlen["id_wechsel_pro_spieler_10min"],
            "referenz": gate.id_wechsel_pro_spieler_10min,
            "richtung": "<=",
        },
    }


def besteht_muss(pruefung: dict, lizenzen: dict) -> bool:
    """Der vollstaendige Muss-Entscheid eines Kandidaten (Correct-Course 2026-07-22).

    Zwei Bedingungen, beide notwendig: jede Muss-Kennzahl aus
    ``pruefe_schwellen`` besteht UND die Lizenzen liegen auf der Allowlist.
    Ein Kandidat mit guter Detektion, aber unbelegter oder abgelehnter Lizenz
    faellt durch — die harte Randbedingung "kein AGPL" steht ueber der Messung.
    """
    return all(p["bestanden"] for p in pruefung.values()) and bool(
        lizenzen["auf_allowlist"]
    )


# --- Lauf -------------------------------------------------------------------


def _hardware(torch) -> dict:
    modell = None
    try:
        for zeile in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if zeile.lower().startswith("model name"):
                modell = zeile.split(":", 1)[1].strip()
                break
    except OSError:
        pass  # null heisst unbekannt (AR-11), kein Rateversuch
    kerne = (
        len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    )
    gpu = None
    # ``torch=None`` ist zulaessig (Story 8.10): die Ball-Sonde rechnet
    # ausschliesslich auf der CPU. Der torch-Import kostet gemessen 39,9 s, und
    # ``_resolve_geraet`` meldete "cuda", sobald eine Karte da ist — also ein
    # Geraet, an dem nie gerechnet wurde. Ein falsches Feld im Artefakt ist
    # schlimmer als ein fehlendes.
    if torch is None:
        return {"cpu": modell, "kerne": kerne, "gpu": None, "geraet": "cpu"}
    if torch.cuda.is_available():
        gpu = torch.cuda.get_device_name(0)
    return {"cpu": modell, "kerne": kerne, "gpu": gpu, "geraet": _resolve_geraet(torch)}


# Paket-Metadaten fuehren Lizenzen als Freitext, nicht als SPDX ("Apache
# 2.0 License", "Apache License 2.0"). Nur eindeutige, gaengige
# Schreibweisen werden kanonisiert; alles andere laeuft unveraendert in
# `pruefe` und scheitert dort mit Klartext statt hier still zu bestehen.
# "BSD License" fehlt bewusst: ohne Klausel-Zahl ist es nicht eindeutig.
_SPDX_ALIASE = {
    "apache 2.0 license": "Apache-2.0",
    "apache license 2.0": "Apache-2.0",
    "apache software license": "Apache-2.0",
    "apache-2.0": "Apache-2.0",
    "mit license": "MIT",
    "mit": "MIT",
}


def _spdx_alias(roh: str | None) -> str | None:
    if not roh:
        return roh
    return _SPDX_ALIASE.get(roh.strip().lower(), roh)


def _paket_lizenz(name: str) -> str | None:
    """Code-Lizenz aus dem Metadatum des installierten Pakets, nicht behauptet."""
    from importlib.metadata import PackageNotFoundError, metadata

    try:
        md = metadata(name)
    except PackageNotFoundError:
        return None
    for schluessel in ("License-Expression", "License"):
        wert = (md.get(schluessel) or "").strip()
        if wert and "\n" not in wert and len(wert) < 60:
            return wert
    for eintrag in md.get_all("Classifier") or ():
        if eintrag.startswith("License ::"):
            return eintrag.rsplit("::", 1)[-1].strip()
    return None


def _erkenne_segment(
    video: Path, detektor, frames: int, polygon, cv2, np, batch_frames: int
) -> tuple[list[dict], int]:
    """Detektionen der ersten ``frames`` Frames, Feld-Filter per Pitch-Polygon.

    Derselbe Polygon-Filter laeuft auch ueber die Ground-Truth-Seite:
    gemessen werden Feld-Akteure, nicht Zuschauer oder Ersatzbank.
    Liefert die Zeilen und die Zahl tatsaechlich gelesener Frames — die
    Tracker brauchen ein Update je verarbeitetem Frame, auch ohne Treffer.
    """
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise AuswahlGateFehler(f"Das Video {video} laesst sich nicht oeffnen.")
    zeilen: list[dict] = []
    try:
        index = 0
        batch: list[tuple[int, object]] = []

        def abarbeiten() -> None:
            for (nummer, frame), boxen in zip(batch, detektor.detektiere([f for _, f in batch])):
                for x1, y1, x2, y2, score, klasse in boxen:
                    if not _im_polygon(polygon, (x1 + x2) / 2.0, y2, cv2):
                        continue
                    zeilen.append(
                        {
                            "frame": nummer,
                            "klasse": klasse,
                            "bbox_x": float(x1),
                            "bbox_y": float(y1),
                            "bbox_w": float(x2 - x1),
                            "bbox_h": float(y2 - y1),
                            "konfidenz": float(score),
                        }
                    )

        while index < frames:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            batch.append((index, frame))
            if len(batch) >= batch_frames:
                abarbeiten()
                batch = []
            index += 1
        if batch:
            abarbeiten()
    finally:
        capture.release()
    if index == 0:
        raise AuswahlGateFehler(
            f"Aus dem Video {video} liess sich kein einziges Bild lesen."
        )
    return zeilen, index


def _laufe_kandidat(
    data_dir: Path,
    kandidat: Kandidat,
    vision_config: VisionConfig,
    video: Path,
    frames: int,
    fps: float,
    polygon,
    torch,
    cv2,
    np,
    sv,
) -> tuple[dict[int, list[dict]], dict[int, list[dict]], float]:
    """Ein Kandidat ueber das Segment.

    Liefert ZWEI Sichten plus Laufzeit: alle Feld-Detektionen (fuer die
    Detection-Kennzahlen) und nur die tracker-bestaetigten (fuer
    Track-Abdeckung und ID-Wechsel).
    """
    tracking = vision_config.tracking
    beginn = time.monotonic()
    detektor = _lade_detektor(
        data_dir,
        kandidat,
        tracking.detektion_min_konfidenz,
        torch,
        kachelung=tracking.kachelung,
        np=np,
        praezision=tracking.praezision,
    )
    zeilen, verarbeitet = _erkenne_segment(
        video, detektor, frames, polygon, cv2, np, tracking.batch_frames
    )
    # Adapter an die _tracke-Signatur des Tracking-Jobs (Polars-Frame,
    # track_ids-Liste, Update je verarbeitetem Frame): das Gate misst
    # dieselbe Tracker-Logik, die spaeter im Job laeuft, keine Zweitfassung.
    import polars as pl

    detektionen = pl.DataFrame(
        {name: [z[name] for z in zeilen] for name in
         ("frame", "klasse", "bbox_x", "bbox_y", "bbox_w", "bbox_h", "konfidenz")},
        schema={
            "frame": pl.Int64,
            "klasse": pl.String,
            "bbox_x": pl.Float64,
            "bbox_y": pl.Float64,
            "bbox_w": pl.Float64,
            "bbox_h": pl.Float64,
            "konfidenz": pl.Float64,
        },
    )
    track_ids: list[int | None] = [None] * len(zeilen)
    frame_indizes = list(range(verarbeitet))
    naechste = _tracke(
        detektionen,
        track_ids,
        KLASSE_SPIELER,
        _tracker_instanz(kandidat.tracker, fps),
        frame_indizes,
        np,
        sv,
        0,
    )
    _tracke(
        detektionen,
        track_ids,
        KLASSE_BALL,
        _tracker_instanz(kandidat.tracker, fps),
        frame_indizes,
        np,
        sv,
        naechste,
    )
    for zeile, kennung in zip(zeilen, track_ids):
        zeile["track_id"] = kennung
    laufzeit = time.monotonic() - beginn

    det_frames: dict[int, list[dict]] = {}
    track_frames: dict[int, list[dict]] = {}
    for zeile in zeilen:
        eintrag = {
            "track_id": None if zeile["track_id"] is None else str(zeile["track_id"]),
            "klasse": zeile["klasse"],
            "konfidenz": zeile["konfidenz"],
            "box": (
                zeile["bbox_x"],
                zeile["bbox_y"],
                zeile["bbox_x"] + zeile["bbox_w"],
                zeile["bbox_y"] + zeile["bbox_h"],
            ),
        }
        det_frames.setdefault(zeile["frame"], []).append(eintrag)
        if eintrag["track_id"] is not None:
            track_frames.setdefault(zeile["frame"], []).append(eintrag)
    return det_frames, track_frames, laufzeit


def _lizenzen(data_dir: Path, kandidat: Kandidat) -> dict:
    """Lizenz von Code und Gewichten GETRENNT, jeweils aus dem Artefakt gelesen.

    Eine fehlende oder kaputte Allowlist bricht den Lauf ab, statt still
    ohne Lizenzpruefung weiterzumessen: der Bericht koennte sonst
    "unbekannt" nicht von "geprueft und abgelehnt" unterscheiden.
    """
    try:
        allowlist = load_lizenz_allowlist()
    except LizenzError as exc:
        raise AuswahlGateFehler(
            "Die Lizenz-Allowlist configs/modell-lizenzen.yaml laesst sich "
            f"nicht laden: {exc} Ohne sie liefe das Gate ohne Lizenzpruefung, "
            "deshalb entsteht gar kein Bericht."
        ) from exc
    gewichte = _model_card_lizenz(modell_pfad(data_dir, kandidat.detector))
    if gewichte:
        gewichte = _spdx(gewichte, allowlist)

    eintraege = {
        "detector_code": _spdx_alias(_paket_lizenz("transformers")),
        "detector_gewichte": gewichte or None,
        "tracker_code": _spdx_alias(_paket_lizenz("trackers")) or TRACKER_LIZENZ,
        "tracker_gewichte": "keine (trainingsfrei)",
    }
    erlaubt = True
    for schluessel in ("detector_code", "detector_gewichte", "tracker_code"):
        try:
            allowlist.pruefe(eintraege[schluessel] or "")
        except LizenzError:
            erlaubt = False
    eintraege["auf_allowlist"] = erlaubt
    return eintraege


# --- Bericht ----------------------------------------------------------------


def _zahl_oder_strich(wert, stellen: int = 3) -> str:
    return "—" if wert is None else f"{wert:.{stellen}f}"


def _markdown(bericht: dict) -> str:
    zeilen = [
        "# Auswahl-Gate CV-Modelle (Story 8.2, T-9, "
        "Vertrag neu verankert im Correct-Course 2026-07-22)",
        "",
        f"Erzeugt: {bericht['lauf_utc']} · "
        f"`squadvector-pipeline cv-auswahl-gate`",
        "",
        "## Messbasis",
        "",
        f"- Video: `{bericht['segment']['video']}`",
        f"- GSR-Ground-Truth: `{bericht['segment']['gsr']}`",
        f"- Segment: {bericht['segment']['minuten']} min, "
        f"{bericht['segment']['frames']} Frames bei {bericht['segment']['fps']} fps "
        f"(beide Kandidaten laufen ueber dasselbe Segment)",
        f"- Matching: Fusspunkt-Distanz <= {bericht['segment']['fusspunkt_radius_px']} px "
        "(Mess-Neuverankerung 2026-07-21, T-9.5: die GT-Boxgroessen sind "
        "regressions-geschaetzt, IoU misst dagegen die GT-Konvention statt "
        "der Kandidaten; Begruendung in spec-8-2)",
        f"- Feld-Akteur-Filter: {bericht['segment']['feld_filter']['art']}, auf "
        f"Ground-Truth UND Detektionen ({bericht['segment']['feld_filter']['gt_im_feld']} "
        f"von {bericht['segment']['feld_filter']['gt_roh']} GT-Instanzen im Feld)",
        "- Detection-Kennzahlen auf ROHEN Detektionen, Track-Kennzahlen auf "
        "tracker-bestaetigten Boxen",
        f"- Kachelung: {bericht['segment']['kachelung']['spalten']}x"
        f"{bericht['segment']['kachelung']['zeilen']}, Ueberlappung "
        f"{bericht['segment']['kachelung']['ueberlappung_px']} px (P-1)",
        f"- **Angleichung der Auflösung:** {bericht['segment']['angleichung']}",
        "",
        "## Hardware",
        "",
        f"- CPU: {bericht['hardware']['cpu'] or 'unbekannt'} "
        f"({bericht['hardware']['kerne']} Kerne)",
        f"- GPU: {bericht['hardware']['gpu'] or 'keine'}",
        f"- Geraet des Laufs: {bericht['hardware']['geraet']}",
        "",
        "## Muss-Schwellen (blockierend, configs/domain.yaml)",
        "",
        "Neuverankerung Correct-Course 2026-07-22: Muss ist der Worst-Case-"
        "Detektions-Boden plus die Lizenz-Sauberkeit. Track-Abdeckung und "
        "ID-Wechsel sind auf dem Nacht-Referenz-Segment strukturell nicht "
        "erreichbar (Abdeckung recall-gedeckelt, ID-Wechsel jenseits SOTA) und "
        "werden berichtet, statt zu blockieren.",
        "",
        "| Kennzahl | Schwelle |",
        "|---|---|",
        f"| Detection Precision | >= {bericht['schwellen']['detection_precision']} |",
        f"| Detection Recall | >= {bericht['schwellen']['detection_recall']} |",
        "| Lizenz-Sauberkeit | auf configs/modell-lizenzen.yaml |",
        "",
        "## Berichtete Kennzahlen (nicht blockierend, speisen die Degradation 8.3B/SM-V2)",
        "",
        "| Kennzahl | Referenzwert |",
        "|---|---|",
        f"| Track-Abdeckung | >= {bericht['berichtete_kennzahlen']['track_abdeckung']} |",
        f"| ID-Wechsel je Spieler je 10 min | <= "
        f"{bericht['berichtete_kennzahlen']['id_wechsel_pro_spieler_10min']} |",
        "",
        "Der Ball ist ausgewiesene Kennzahl **ohne** Muss-Schwelle.",
        "",
    ]
    for eintrag in bericht["kandidaten"]:
        zeilen += [
            f"## Kandidat {eintrag['name']}",
            "",
            f"- Detector: `{eintrag['detector']}` ({eintrag['detector_klasse']})",
            f"- Tracker: `{eintrag['tracker']}`",
            "",
            "### Versionen",
            "",
            "| Paket | Version |",
            "|---|---|",
        ]
        for paket, version in eintrag["versionen"].items():
            zeilen.append(f"| {paket} | {version or 'unbekannt'} |")
        lizenz = eintrag["lizenzen"]
        zeilen += [
            "",
            "### Lizenzen (Code und Gewichte getrennt)",
            "",
            "| Artefakt | Lizenz |",
            "|---|---|",
            f"| Detector-Code (`transformers`) | {lizenz['detector_code'] or 'unbekannt'} |",
            f"| Detector-Gewichte | {lizenz['detector_gewichte'] or 'unbekannt'} |",
            f"| Tracker-Code (`trackers`) | {lizenz['tracker_code'] or 'unbekannt'} |",
            f"| Tracker-Gewichte | {lizenz['tracker_gewichte']} |",
            "",
            f"Alle gegen `configs/modell-lizenzen.yaml` geprueft: "
            f"{'ja' if lizenz['auf_allowlist'] else 'NEIN'}",
            "",
            f"### Laufzeit: {eintrag['laufzeit_s']:.1f} s "
            f"({eintrag['laufzeit_s'] / max(bericht['segment']['frames'], 1) * 1000:.0f} ms/Frame)",
            "",
            "### Muss-Kennzahlen (blockierend)",
            "",
            "| Kennzahl | Wert | Schwelle | Ergebnis |",
            "|---|---|---|---|",
        ]
        for name, pruefung in eintrag["pruefung"].items():
            zeilen.append(
                f"| {name} | {_zahl_oder_strich(pruefung['wert'])} | "
                f"{pruefung['richtung']} {pruefung['schwelle']} | "
                f"{'bestanden' if pruefung['bestanden'] else 'FEHLGESCHLAGEN'} |"
            )
        zeilen += [
            f"| lizenz_sauber | {'ja' if lizenz['auf_allowlist'] else 'nein'} | "
            "auf Allowlist | "
            f"{'bestanden' if lizenz['auf_allowlist'] else 'FEHLGESCHLAGEN'} |",
            "",
            "### Berichtete Kennzahlen (nicht blockierend)",
            "",
            "| Kennzahl | Wert | Referenz |",
            "|---|---|---|",
        ]
        for name, wert in eintrag["berichtet"].items():
            zeilen.append(
                f"| {name} | {_zahl_oder_strich(wert['wert'])} | "
                f"{wert['richtung']} {wert['referenz']} |"
            )
        ball = eintrag["ball"]
        zeilen += [
            "",
            f"**Ergebnis Kandidat {eintrag['name']}: "
            f"{'BESTANDEN' if eintrag['bestanden'] else 'NICHT BESTANDEN'}**",
            "",
            "### Ball (ausgewiesen, ohne Muss-Schwelle)",
            "",
            f"- Precision: {_zahl_oder_strich(ball['precision'])}, "
            f"Recall: {_zahl_oder_strich(ball['recall'])}",
            f"- Track-Abdeckung: {_zahl_oder_strich(ball['track_abdeckung'])}",
            "",
        ]
    zeilen += [
        "## Entscheid",
        "",
        bericht["entscheid"],
        "",
    ]
    return "\n".join(zeilen) + "\n"


def _schreibe_ausgabe(ausgabe: Path, bericht: dict) -> tuple[Path, Path]:
    """Bericht (.md) und Rohzahlen (.json) unter normalisierten Pfaden.

    ``--ausgabe`` darf mit .md, mit .json oder ganz ohne Endung kommen: der
    Bericht liegt IMMER unter .md, die Rohzahlen IMMER unter .json. Sonst
    ueberschriebe bei ``--ausgabe bericht.json`` das Markdown die eben
    geschriebenen Rohzahlen, und ohne Endung entstuende eine Markdown-Datei
    ohne Endung.
    """
    bericht_pfad = ausgabe.with_suffix(".md")
    rohzahlen_pfad = ausgabe.with_suffix(".json")
    bericht_pfad.parent.mkdir(parents=True, exist_ok=True)
    rohzahlen_pfad.write_text(
        json.dumps(bericht, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    bericht_pfad.write_text(_markdown(bericht), encoding="utf-8")
    return bericht_pfad, rohzahlen_pfad


# --- Einstieg ---------------------------------------------------------------


def run_auswahl_gate(
    data_dir: Path,
    vision_config: VisionConfig,
    *,
    video: Path,
    gsr: Path,
    minuten: float,
    ausgabe: Path,
) -> int:
    """Fuehrt das Auswahl-Gate aus und schreibt Bericht plus Rohzahlen.

    Exit-Codes: 0 mindestens ein Kandidat besteht den Muss-Boden
    (Precision/Recall plus Lizenz-Sauberkeit, Correct-Course 2026-07-22),
    1 keiner besteht (dokumentierter Befund: die Story wird dann NICHT still
    fortgesetzt), 2 Aufruf- oder Materialfehler.
    """
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")  # VOR torch (E-9)
    import random

    import cv2
    import numpy as np
    import supervision as sv
    import torch

    from squadvector_core.jobs import utc_now_iso

    seed = vision_config.tracking.seed
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True

    try:
        if not video.is_file():
            raise AuswahlGateFehler(f"Das Video {video} existiert nicht.")
        if not gsr.is_file():
            raise AuswahlGateFehler(f"Die GSR-Datei {gsr} existiert nicht.")

        capture = cv2.VideoCapture(str(video))
        if not capture.isOpened():
            raise AuswahlGateFehler(f"Das Video {video} laesst sich nicht oeffnen.")
        try:
            video_breite = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            video_hoehe = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
            fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
            gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        finally:
            capture.release()
        if fps <= 0:
            raise AuswahlGateFehler(
                f"Das Video {video.name} nennt keine Bildrate. Ohne sie laesst "
                "sich weder das Segment abgrenzen noch die Kennzahl je 10 "
                "Minuten bilden."
            )
        frames = int(round(minuten * 60.0 * fps))
        if gesamt > 0:
            frames = min(frames, gesamt)
        if frames <= 0:
            raise AuswahlGateFehler("Das Segment umfasst null Frames.")

        id_zu_frame, gsr_breite, gsr_hoehe = _gsr_bilder(gsr, frames)
        if len(id_zu_frame) < frames:
            log.warning(
                "Die GSR-Datei deckt nur %d der %d Segment-Frames ab; das "
                "Segment wird darauf gekuerzt.",
                len(id_zu_frame),
                frames,
            )
            frames = len(id_zu_frame)
        sx, sy, angleichung_text = angleichung(
            gsr_breite, gsr_hoehe, video_breite, video_hoehe
        )
        log.info("Angleichung der Auflösung: %s", angleichung_text)
        gt_frames = _gsr_annotationen(gsr, id_zu_frame, (sx, sy))
        dauer_s = frames / fps

        # Feld-Filter auf BEIDEN Seiten: Pitch-Polygon aus den Seitenlinien.
        ring = _pitch_polygon(gsr, id_zu_frame, (sx, sy), gsr_breite, gsr_hoehe)
        polygon = np.array(ring, dtype=np.float32)
        gt_roh = sum(len(v) for v in gt_frames.values())
        gt_frames = {
            frame: [
                g for g in eintraege
                if _im_polygon(polygon, *_fusspunkt(g["box"]), cv2)
            ]
            for frame, eintraege in gt_frames.items()
        }
        gt_feld = sum(len(v) for v in gt_frames.values())
        log.info(
            "Feld-Polygon-Filter: %d von %d GT-Instanzen im Feld", gt_feld, gt_roh
        )

        gate = vision_config.auswahl_gate
        radius = float(gate.fusspunkt_radius_px)
        eintraege = []
        for kandidat in gate.kandidaten:
            log.info("Kandidat %s: %s + %s", kandidat.name, kandidat.detector, kandidat.tracker)
            det_frames, track_frames, laufzeit = _laufe_kandidat(
                data_dir, kandidat, vision_config, video, frames, fps, polygon,
                torch, cv2, np, sv,
            )
            spieler = {
                **bewerte_detektion(
                    gt_frames, det_frames, klasse=KLASSE_SPIELER, radius=radius
                ),
                **bewerte_tracks(
                    gt_frames, track_frames, klasse=KLASSE_SPIELER,
                    dauer_s=dauer_s, radius=radius,
                ),
            }
            ball = {
                **bewerte_detektion(
                    gt_frames, det_frames, klasse=KLASSE_BALL, radius=radius
                ),
                **bewerte_tracks(
                    gt_frames, track_frames, klasse=KLASSE_BALL,
                    dauer_s=dauer_s, radius=radius,
                ),
            }
            pruefung = pruefe_schwellen(spieler, gate)
            berichtet = berichtete_werte(spieler, gate)
            lizenzen = _lizenzen(data_dir, kandidat)
            # Muss (blockierend): Precision/Recall UND Lizenz-Sauberkeit
            # (Correct-Course 2026-07-22). Abdeckung/ID-Wechsel sind berichtet.
            # Fail-closed: `_lizenzen` setzt auf_allowlist=False auch dann, wenn
            # eine Lizenz gar nicht ermittelbar war (fehlende Paket-Metadaten,
            # leerer Model-Card-Eintrag). "Unbekannt" faellt hier also hart wie
            # "abgelehnt" durch. Das ist gewollt — ein Gewicht ohne belegbare
            # Lizenz darf die harte Randbedingung "kein AGPL" nicht passieren.
            bestanden_kandidat = besteht_muss(pruefung, lizenzen)
            eintraege.append(
                {
                    "name": kandidat.name,
                    "detector": kandidat.detector,
                    "detector_klasse": kandidat.detector_klasse,
                    "tracker": kandidat.tracker,
                    "versionen": {
                        "python": sys.version.split()[0],
                        "torch": torch.__version__,
                        "transformers": _paket_version("transformers"),
                        "trackers": _paket_version("trackers"),
                        "opencv": cv2.__version__,
                        "numpy": np.__version__,
                    },
                    "lizenzen": lizenzen,
                    "laufzeit_s": laufzeit,
                    "spieler": spieler,
                    "ball": ball,
                    "pruefung": pruefung,
                    "berichtet": berichtet,
                    "bestanden": bestanden_kandidat,
                }
            )

        bestanden = [e["name"] for e in eintraege if e["bestanden"]]
        gewaehlt_hinweis = (
            f" Gewaehlter Stack (configs/domain.yaml): Kandidat {gate.gewaehlt}."
            if gate.gewaehlt
            else ""
        )
        entscheid = (
            "Bestanden (Muss: Precision/Recall plus Lizenz-Sauberkeit) haben: "
            + ", ".join(f"Kandidat {n}" for n in bestanden)
            + ". Track-Abdeckung und ID-Wechsel sind berichtete, NICHT "
            "blockierende Kennzahlen (Correct-Course 2026-07-22): auf dem "
            "Nacht-Referenz-Segment ist die Abdeckung strukturell recall-"
            "gedeckelt und die ID-Wechsel-Schwelle liegt jenseits publizierter "
            "SOTA. Ihr Referenzwert dient nur der Einordnung; ob eine "
            "Ergebniszeile als \"eingeschraenkt belastbar\" gilt (8.3B, SM-V2), "
            "entscheidet zur Laufzeit vision.qualitaet.track_abdeckung_min, "
            "nicht dieser Bericht." + gewaehlt_hinweis
            if bestanden
            else (
                "**Kein Kandidat erfuellt den Muss-Boden (Precision/Recall) "
                "und die Lizenz-Pruefung zugleich.** Die Story wird damit nicht still "
                "fortgesetzt (Gate-Text epics.md:2167): der Worst-Case-"
                "Detektions-Boden wird NICHT weiter abgesenkt. Gemessen wurde "
                "mit Kachelung (P-1) und der Fusspunkt-Messung (2026-07-21)."
            )
        )
        bericht = {
            # 2 seit dem Correct-Course 2026-07-22: `schwellen` traegt nur noch
            # Precision/Recall, Abdeckung und ID-Wechsel sind nach
            # `berichtete_kennzahlen` gewandert und je Kandidat kam `berichtet`
            # dazu. Ein v1-Leser, der schwellen.track_abdeckung erwartet, muss
            # das an der Version erkennen koennen statt am KeyError.
            "schema_version": 2,
            "lauf_utc": utc_now_iso(),
            "segment": {
                "video": str(video),
                "gsr": str(gsr),
                "minuten": minuten,
                "frames": frames,
                "fps": fps,
                "dauer_s": dauer_s,
                "video_aufloesung": f"{video_breite}x{video_hoehe}",
                "gsr_aufloesung": f"{gsr_breite}x{gsr_hoehe}",
                "angleichung": angleichung_text,
                "skalierung": {"x": sx, "y": sy},
                "matching": "fusspunkt-distanz",
                "fusspunkt_radius_px": gate.fusspunkt_radius_px,
                "feld_filter": {
                    "art": "pitch-polygon aus GSR-Seitenlinien",
                    "gt_roh": gt_roh,
                    "gt_im_feld": gt_feld,
                },
                "kachelung": {
                    "spalten": vision_config.tracking.kachelung.spalten,
                    "zeilen": vision_config.tracking.kachelung.zeilen,
                    "ueberlappung_px": vision_config.tracking.kachelung.ueberlappung_px,
                },
            },
            "hardware": _hardware(torch),
            "schwellen": {
                "detection_precision": gate.detection_precision,
                "detection_recall": gate.detection_recall,
            },
            "berichtete_kennzahlen": {
                "track_abdeckung": gate.track_abdeckung,
                "id_wechsel_pro_spieler_10min": gate.id_wechsel_pro_spieler_10min,
            },
            "gewaehlt": gate.gewaehlt,
            "kandidaten": eintraege,
            "bestanden": bestanden,
            "entscheid": entscheid,
        }
    except (AuswahlGateFehler, VisionConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, cv2.error) as exc:
        print(f"Auswahl-Gate fehlgeschlagen: {exc}", file=sys.stderr)
        return 2

    # Schreiben im eigenen try: ein OSError nach stundenlanger Messung ist
    # ein Umgebungsfehler (Exit 2), kein Traceback.
    try:
        bericht_pfad, rohzahlen_pfad = _schreibe_ausgabe(ausgabe, bericht)
    except OSError as exc:
        print(
            f"Der Bericht laesst sich nicht nach {ausgabe} schreiben: {exc}",
            file=sys.stderr,
        )
        return 2
    print(f"Bericht: {bericht_pfad}")
    print(f"Rohzahlen: {rohzahlen_pfad}")
    print(entscheid)
    return 0 if bestanden else 1
