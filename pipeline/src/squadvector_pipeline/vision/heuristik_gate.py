"""8.3B-Heuristik-Gate: Pass- und Schuss-Praezision gegen annotierte Minuten.

Das Gate faehrt Detektion, Team-Zuordnung, Tracking, Feldkalibrierung,
Kamerakompensation und die Kennzahlen-Aggregation ueber DIESELBEN Funktionen
wie der Voll-Lauf-Job (``run_tracking``) auf den ersten Minuten des
annotierten Referenz-Auszugs und vergleicht die erkannten Ereignisse gegen
die BAS-Ground-Truth. Es misst NICHT die Erkennungsguete des Detektors (das
tut das Auswahl-Gate aus Story 8.2), sondern allein die Pass- und
Schuss-Heuristik aus ``kennzahlen.erkenne_ereignisse``.

Die Muss-Schwellen (``qualitaet.pass_praezision_min``,
``qualitaet.schuss_praezision_min``) werden im Bericht von den berichteten
Kennzahlen (Recall, Stichprobengroesse) getrennt. Ein Wert unterhalb der
Schwelle wird berichtet, nie angepasst: er degradiert den Wert zu
"eingeschraenkt belastbar" (SM-V2), er blockiert die Story nicht.

Die schweren Bibliotheken (cv2, torch, numpy, polars, supervision) werden
erst im Aufruf importiert (AD-6), nie beim Modul-Import.
"""

from __future__ import annotations

import json
from pathlib import Path

from squadvector_core.jobs import utc_now_iso
from squadvector_core.vision import VisionConfig

# Fachliche Zuordnung der BAS-Labels auf unser Ereignis-Vokabular. HIGH PASS
# und CROSS sind Pass-Varianten (hoher bzw. geflankter Pass), GOAL ist ein
# erfolgreicher Schuss und zaehlt als SHOT. Alles andere (DRIVE, OUT,
# TACKLE, THROW IN, FREE KICK, HEADER, ...) ist kein von der Heuristik
# erkennbares Ereignis und geht nicht in die Ground-Truth-Stichprobe ein.
_BAS_ZU_TYP = {
    "PASS": "pass",
    "HIGH PASS": "pass",
    "CROSS": "pass",
    "SHOT": "schuss",
    "GOAL": "schuss",
}


class HeuristikGateFehler(Exception):
    """Aufruf- oder Materialfehler des Gates (deutsche Meldung)."""


# --- Ground-Truth und Matching (rein, ohne Video, direkt testbar) -----------


def _bas_ereignisse(bas: dict, minuten: float) -> list[dict]:
    """BAS-Aktionen der ersten ``minuten`` auf ``{typ, zeit_s}`` reduzieren.

    ``position`` ist die Zeit in Millisekunden ab Clip-Start; nur die von der
    Heuristik ueberhaupt erkennbaren Labels (``_BAS_ZU_TYP``) zaehlen als
    Ground Truth, damit Recall nicht an DRIVE oder THROW IN gemessen wird.
    """
    grenze_s = minuten * 60.0
    ereignisse: list[dict] = []
    for aktion in bas.get("actions", ()):
        typ = _BAS_ZU_TYP.get(str(aktion.get("label", "")).upper())
        if typ is None:
            continue
        try:
            zeit_s = float(aktion["position"]) / 1000.0
        except (KeyError, TypeError, ValueError):
            continue
        if zeit_s < 0.0 or zeit_s > grenze_s:
            continue
        ereignisse.append({"typ": typ, "zeit_s": zeit_s})
    return ereignisse


def _matche(erkannt_zeiten: list[float], wahr_zeiten: list[float], toleranz_s: float) -> dict:
    """Greedy Eins-zu-eins-Matching erkannter gegen wahre Zeitstempel.

    Jedes erkannte Ereignis trifft hoechstens ein Ground-Truth-Ereignis und
    umgekehrt: ein doppelt getroffenes GT zaehlt nur einmal. Praezision ist
    ``null`` (nicht 0), wenn nichts erkannt wurde — 0/0 ist nicht bewertbar
    (AR-11). Recall ist ``null``, wenn es keine Ground Truth gibt, sonst der
    Anteil getroffener GT (0.0 bei null Erkennungen mit vorhandener GT).
    """
    erkannt = sorted(erkannt_zeiten)
    wahr = sorted(wahr_zeiten)
    vergeben = [False] * len(wahr)
    richtig_positiv = 0
    for zeit in erkannt:
        bester = -1
        bester_abstand = toleranz_s
        for i, w in enumerate(wahr):
            if vergeben[i]:
                continue
            abstand = abs(w - zeit)
            if abstand <= bester_abstand:
                bester_abstand = abstand
                bester = i
        if bester >= 0:
            vergeben[bester] = True
            richtig_positiv += 1
    erkannt_gesamt = len(erkannt)
    wahr_gesamt = len(wahr)
    return {
        "richtig_positiv": richtig_positiv,
        "erkannt_gesamt": erkannt_gesamt,
        "wahr_gesamt": wahr_gesamt,
        "praezision": (richtig_positiv / erkannt_gesamt) if erkannt_gesamt else None,
        "recall": (richtig_positiv / wahr_gesamt) if wahr_gesamt else None,
        "toleranz_s": toleranz_s,
    }


def bewerte(erkannt: list[dict], wahr: list[dict], config: VisionConfig) -> dict:
    """Praezision, Recall und Stichprobe je Ereignisart (pass, schuss).

    ``erkannt`` sind die Ereignisse aus ``kennzahlen.erkenne_ereignisse``,
    ``wahr`` die aus ``_bas_ereignisse``. Beide tragen ``typ`` und ``zeit_s``.
    """
    toleranz = config.aggregation.heuristik_toleranz_s
    ergebnis: dict[str, dict] = {}
    for typ in ("pass", "schuss"):
        ergebnis[typ] = _matche(
            [e["zeit_s"] for e in erkannt if e["typ"] == typ],
            [w["zeit_s"] for w in wahr if w["typ"] == typ],
            toleranz,
        )
    return ergebnis


# --- Voll-Lauf-Kette auf dem Segment ---------------------------------------


def _tracks_aus_video(data_dir: Path, config: VisionConfig, video: Path, frames: int, cv2, np, pl, torch, sv):
    """Detektion, Team-Zuordnung und Tracking der ersten ``frames`` Frames.

    Nutzt die Bausteine des Voll-Lauf-Jobs (``_lade_detektor``, ``_teams``,
    ``_tracke``); der Rasen-Filter gilt wie im Job nur fuer Spieler, der Ball
    laeuft ungefiltert durch (Story 8.3). Liefert den Tracks-DataFrame (mit
    ``team`` und ``zeit_s``), die verarbeiteten Frame-Indizes und die fps.
    """
    from . import tracking
    from .preflight import rasen_maske

    gewaehlt = config.auswahl_gate.kandidat(
        config.auswahl_gate.gewaehlt or config.auswahl_gate.kandidaten[0].name
    )
    detektor = tracking._lade_detektor(
        data_dir,
        gewaehlt,
        config.tracking.detektion_min_konfidenz,
        torch,
        kachelung=config.tracking.kachelung,
        np=np,
    )
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise HeuristikGateFehler(f"Das Video {video} laesst sich nicht oeffnen.")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    zeilen: list[dict] = []
    verarbeitet: list[int] = []
    try:
        index = 0
        batch: list[tuple[int, object]] = []

        def abarbeiten() -> None:
            for (nummer, frame), boxen in zip(batch, detektor.detektiere([f for _, f in batch])):
                maske = rasen_maske(frame, cv2)
                lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
                for x1, y1, x2, y2, score, klasse in boxen:
                    if klasse == tracking.KLASSE_SPIELER and not tracking._auf_rasen(
                        maske, (x1 + x2) / 2.0, y2, config.tracking.rasen_pruef_radius_px, np
                    ):
                        continue
                    lab_a, lab_b = (
                        tracking._torso_farbe(lab, maske, (x1, y1, x2, y2), np)
                        if klasse == tracking.KLASSE_SPIELER
                        else (None, None)
                    )
                    zeilen.append(
                        {
                            "frame": nummer,
                            "zeit_s": (nummer / fps) if fps > 0 else None,
                            "klasse": klasse,
                            "team": None,
                            "bbox_x": float(x1),
                            "bbox_y": float(y1),
                            "bbox_w": float(x2 - x1),
                            "bbox_h": float(y2 - y1),
                            "konfidenz": float(score),
                            "lab_a": lab_a,
                            "lab_b": lab_b,
                        }
                    )
            verarbeitet.extend(nummer for nummer, _ in batch)

        while index < frames:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            batch.append((index, frame))
            if len(batch) >= config.tracking.batch_frames:
                abarbeiten()
                batch = []
            index += 1
        if batch:
            abarbeiten()
    finally:
        capture.release()
    if not verarbeitet:
        raise HeuristikGateFehler(f"Aus dem Video {video} liess sich kein Bild lesen.")

    detektionen = pl.DataFrame(
        zeilen,
        schema={
            "frame": pl.Int64,
            "zeit_s": pl.Float64,
            "klasse": pl.Utf8,
            "team": pl.Utf8,
            "bbox_x": pl.Float64,
            "bbox_y": pl.Float64,
            "bbox_w": pl.Float64,
            "bbox_h": pl.Float64,
            "konfidenz": pl.Float64,
            "lab_a": pl.Float64,
            "lab_b": pl.Float64,
        },
    )
    detektionen, _ = tracking._teams(detektionen, config, np, pl)
    track_ids: list[int | None] = [None] * detektionen.height
    naechste = tracking._tracke(
        detektionen,
        track_ids,
        tracking.KLASSE_SPIELER,
        tracking._tracker_instanz(gewaehlt.tracker, fps),
        verarbeitet,
        np,
        sv,
        0,
    )
    tracking._tracke(
        detektionen,
        track_ids,
        tracking.KLASSE_BALL,
        tracking._tracker_instanz(gewaehlt.tracker, fps),
        verarbeitet,
        np,
        sv,
        naechste,
    )
    tracks = (
        detektionen.with_columns(pl.Series("track_id", track_ids, dtype=pl.Int64))
        .filter(pl.col("track_id").is_not_null())
        .select(tracking.TRACKS_SPALTEN)
        .sort(["frame", "track_id"])
    )
    return tracks, verarbeitet, fps


def _erkenne_ereignisse_aus_video(data_dir: Path, config: VisionConfig, video: Path, minuten: float) -> tuple[list[dict], dict]:
    """Die volle Job-Kette bis zu den erkannten Ereignissen, auf dem Segment.

    Liefert die erkannten Pass-/Schuss-Ereignisse und eine Lauf-Bilanz
    (verarbeitete Frames, fps, Kalibrierungsguete, Zahl der Positionen).
    """
    import cv2
    import numpy as np
    import polars as pl
    import supervision as sv
    import torch

    from . import tracking
    from .kalibrierung import fitte_homographie, fitte_segmente, reprojektionsfehler, sammle_linienpunkte
    from .kamerabewegung import schaetze_drift
    from .kennzahlen import erkenne_ereignisse, positionen as berechne_positionen

    torch.manual_seed(config.tracking.seed)
    np.random.seed(config.tracking.seed)
    cv2.setRNGSeed(config.tracking.seed)

    probe = cv2.VideoCapture(str(video))
    if not probe.isOpened():
        raise HeuristikGateFehler(f"Das Video {video} laesst sich nicht oeffnen.")
    fps = float(probe.get(cv2.CAP_PROP_FPS) or 0.0)
    probe.release()
    if fps <= 0.0:
        raise HeuristikGateFehler(f"Das Video {video} nennt keine gueltige Bildrate.")
    frames = max(1, int(round(minuten * 60.0 * fps)))

    tracks, verarbeitet, fps = _tracks_aus_video(data_dir, config, video, frames, cv2, np, pl, torch, sv)

    linienpunkte, _ = sammle_linienpunkte(video, config, cv2, np)
    homographie, korrespondenzen = fitte_homographie(linienpunkte, config, cv2, np)
    kalibrierung = fitte_segmente(korrespondenzen, homographie, config, cv2, np)
    reproj_meter = reprojektionsfehler(korrespondenzen, kalibrierung, np)
    referenz_frame = verarbeitet[len(verarbeitet) // 2] if verarbeitet else 0
    drift = schaetze_drift(video, referenz_frame, config, cv2, np)

    tracks_im_pitch, _ = tracking._filtere_ball_ausserhalb_pitch(tracks, kalibrierung, drift, np, pl)
    positionen = berechne_positionen(tracks_im_pitch, kalibrierung, drift, config, np, pl)
    ereignisse = erkenne_ereignisse(positionen, config, np, pl)
    bilanz = {
        "frames_verarbeitet": len(verarbeitet),
        "fps": fps,
        "reprojektionsfehler_meter": reproj_meter,
        "positionen": positionen.height,
        "erkannt_paesse": sum(1 for e in ereignisse if e["typ"] == "pass"),
        "erkannt_schuesse": sum(1 for e in ereignisse if e["typ"] == "schuss"),
    }
    return ereignisse, bilanz


# --- Bericht ----------------------------------------------------------------


def _zahl(wert, stellen: int = 3) -> str:
    return "—" if wert is None else f"{wert:.{stellen}f}"


def _markdown(bericht: dict) -> str:
    muss = bericht["muss_schwellen"]
    zeilen = [
        "# Heuristik-Gate: Pass- und Schuss-Erkennung",
        "",
        f"Erzeugt: {bericht['erzeugt_utc']}",
        f"Video: `{bericht['video']}`",
        f"Ground Truth: `{bericht['ground_truth']}`",
        f"Gemessenes Fenster: {bericht['minuten']:.1f} min "
        f"({bericht['bilanz']['frames_verarbeitet']} Frames, {bericht['bilanz']['fps']:.1f} fps)",
        f"Matching-Toleranz: {bericht['toleranz_s']:.1f} s",
        f"Reprojektionsfehler der Kalibrierung: {_zahl(bericht['bilanz']['reprojektionsfehler_meter'])} m",
        "",
        "## Muss-Schwellen (blockierend laut Spec, Schwellen unveraendert)",
        "",
        "| Ereignis | Praezision | Muss-Schwelle | erfuellt |",
        "|---|---|---|---|",
    ]
    for typ, schwelle in (("pass", muss["pass_praezision_min"]), ("schuss", muss["schuss_praezision_min"])):
        werte = bericht["ereignisse"][typ]
        p = werte["praezision"]
        erfuellt = "—" if p is None else ("ja" if p >= schwelle else "nein (eingeschraenkt belastbar)")
        zeilen.append(f"| {typ} | {_zahl(p)} | {schwelle:.2f} | {erfuellt} |")
    zeilen += [
        "",
        "## Berichtete Kennzahlen (nicht blockierend)",
        "",
        "| Ereignis | Praezision | Recall | richtig positiv | erkannt | Ground Truth (Stichprobe) |",
        "|---|---|---|---|---|---|",
    ]
    for typ in ("pass", "schuss"):
        w = bericht["ereignisse"][typ]
        zeilen.append(
            f"| {typ} | {_zahl(w['praezision'])} | {_zahl(w['recall'])} | "
            f"{w['richtig_positiv']} | {w['erkannt_gesamt']} | {w['wahr_gesamt']} |"
        )
    zeilen += [
        "",
        "> Eine Praezision unterhalb der Muss-Schwelle wird berichtet, nicht "
        "angepasst: der Wert gilt als eingeschraenkt belastbar (SM-V2) und "
        "degradiert die betroffene Kennzahl, er blockiert die Story nicht. "
        "Null erkannte Ereignisse liefern eine nicht bewertbare Praezision (—).",
        "",
    ]
    return "\n".join(zeilen)


def _schreibe_ausgabe(ausgabe: Path, bericht: dict) -> tuple[Path, Path]:
    ausgabe.parent.mkdir(parents=True, exist_ok=True)
    md_pfad = ausgabe.with_suffix(".md")
    json_pfad = ausgabe.with_suffix(".json")
    md_pfad.write_text(_markdown(bericht), encoding="utf-8")
    json_pfad.write_text(json.dumps(bericht, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return md_pfad, json_pfad


def run_heuristik_gate(
    data_dir: Path, video: Path, bas: Path, ausgabe: Path, minuten: float, config: VisionConfig
) -> int:
    """CLI-Einstieg: fuehrt das Gate aus und schreibt den Bericht.

    ``data_dir`` traegt die Modell-Gewichte unter ``models/`` (dieselben, die
    der Voll-Lauf-Job laedt). Exit-Codes: 0 Bericht geschrieben, 2 Aufruf-
    oder Materialfehler.
    """
    if not video.is_file():
        print(f"Video nicht gefunden: {video}", flush=True)
        return 2
    if not bas.is_file():
        print(f"BAS-Ground-Truth nicht gefunden: {bas}", flush=True)
        return 2
    try:
        bas_daten = json.loads(bas.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"BAS-Datei nicht lesbar: {exc}", flush=True)
        return 2

    # Die Voll-Lauf-Kette wirft auch KalibrierungFehlt (kein Feld fitbar),
    # VideoUnlesbar (Video defekt) und ModellFehlt (Gewichte fehlen). Alle
    # bedeuten fuer das Gate dasselbe: die Messung ist nicht durchfuehrbar,
    # deutscher Grund plus Exit 2, kein nackter Traceback (Spec Block-If).
    from .kalibrierung import KalibrierungFehlt
    from .preflight import VideoUnlesbar
    from .tracking import ModellFehlt

    try:
        erkannt, bilanz = _erkenne_ereignisse_aus_video(data_dir, config, video, minuten)
    except (HeuristikGateFehler, KalibrierungFehlt, VideoUnlesbar, ModellFehlt) as exc:
        print(str(exc), flush=True)
        return 2

    wahr = _bas_ereignisse(bas_daten, minuten)
    ereignisse = bewerte(erkannt, wahr, config)
    bericht = {
        "erzeugt_utc": utc_now_iso(),
        "video": str(video),
        "ground_truth": str(bas),
        "minuten": minuten,
        "toleranz_s": config.aggregation.heuristik_toleranz_s,
        "muss_schwellen": {
            "pass_praezision_min": config.qualitaet.pass_praezision_min,
            "schuss_praezision_min": config.qualitaet.schuss_praezision_min,
        },
        "bilanz": bilanz,
        "ereignisse": ereignisse,
    }
    md_pfad, json_pfad = _schreibe_ausgabe(ausgabe, bericht)
    print(f"Bericht geschrieben: {md_pfad} und {json_pfad}", flush=True)
    return 0
