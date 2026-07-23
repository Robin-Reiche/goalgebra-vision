"""Kamerabewegungs-Kompensation (Story 8.3A): Drift gegen einen Referenz-Frame.

Die Kamera steht fest (Aufnahme-Anforderung), der erwartete Normalfall ist
also ``stabil: true`` und eine Kompensation, die praktisch Identitaet ist.
Genau deshalb wird GEMESSEN statt vorausgesetzt: Wind und Mastschwingung
sind real, und eine still angewandte Rauschkorrektur waere schlimmer als
keine. Die gemessene Drift steht als eigenes Artefakt da.

Verfahren je Keyframe: Feature-Punkte einmal auf dem Referenz-Frame
(``goodFeaturesToTrack``), optischer Fluss dorthin
(``calcOpticalFlowPyrLK``), daraus eine partielle Affine per RANSAC —
bewegte Spieler fallen als Ausreisser raus. Zwischen den Keyframes wird
linear interpoliert.

``cv2`` und ``numpy`` kommen als Parameter herein und werden nie auf
Modulebene importiert (AD-6).
"""

from __future__ import annotations

import logging
from pathlib import Path

from squadvector_core.vision import VisionConfig

from .preflight import VideoUnlesbar

log = logging.getLogger("squadvector.vision")

PHASE_NAME = "kamerakompensation"

# Die sechs Werte der 2x3-Affine in cv2-Reihenfolge (zeilenweise). Sie sind
# zugleich die Spalten von calibration/kamerabewegung.parquet.
MATRIX_FELDER = ("m00", "m01", "m02", "m10", "m11", "m12")
DRIFT_SPALTEN = ("frame", "dx", "dy", *MATRIX_FELDER, "stabil")

# Verfahrensparameter von goodFeaturesToTrack und calcOpticalFlowPyrLK, keine
# fachlichen Schwellen — dieselbe Rolle wie die Canny- und Hough-Werte in
# preflight._linien_segmente. Die fachlichen Groessen (Keyframe-Abstand,
# Punktzahl, Drift-Toleranz, RANSAC-Radius) stehen in configs/domain.yaml.
_FEATURE_QUALITAET = 0.01
_FEATURE_MIN_ABSTAND = 10
_FLUSS_FENSTER = (21, 21)
_FLUSS_STUFEN = 3
# estimateAffinePartial2D braucht zwei Punktepaare; RANSAC braucht Ueberschuss,
# um Ausreisser ueberhaupt als solche erkennen zu koennen.
_MIN_FLUSS_PUNKTE = 6


def _leere_zeile(frame: int) -> dict:
    """Keyframe ohne fitbare Transformation: durchgehend null (AR-11).

    null heisst "nicht gemessen", nie "keine Drift". Die Interpolation in
    ``kompensiere`` ueberbrueckt solche Keyframes.
    """
    zeile = {name: None for name in DRIFT_SPALTEN}
    zeile["frame"] = frame
    return zeile


def _keyframe(frame_index: int, frame, referenz_grau, punkte, config: VisionConfig, cv2, np) -> dict:
    kalib = config.kalibrierung
    grau = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    verfolgt, status, _ = cv2.calcOpticalFlowPyrLK(
        referenz_grau,
        grau,
        punkte,
        None,
        winSize=_FLUSS_FENSTER,
        maxLevel=_FLUSS_STUFEN,
    )
    if verfolgt is None or status is None:
        return _leere_zeile(frame_index)
    gefunden = status.reshape(-1) == 1
    if int(gefunden.sum()) < _MIN_FLUSS_PUNKTE:
        return _leere_zeile(frame_index)
    # Gefittet wird Keyframe -> Referenz, also gleich die RUECK-Transformation:
    # sie ist genau das, was kompensiere anwendet, und muss nicht invertiert
    # werden. dx/dy sind entsprechend der Rueck-Versatz — ein um +5 px nach
    # rechts verschobener Keyframe liefert dx = -5.
    matrix, _ = cv2.estimateAffinePartial2D(
        verfolgt.reshape(-1, 2)[gefunden],
        punkte.reshape(-1, 2)[gefunden],
        method=cv2.RANSAC,
        ransacReprojThreshold=kalib.ransac_toleranz_px,
    )
    if matrix is None or not np.all(np.isfinite(matrix)):
        return _leere_zeile(frame_index)
    werte = [float(v) for v in np.asarray(matrix, dtype="float64").reshape(-1)]
    zeile = {"frame": frame_index, "dx": werte[2], "dy": werte[5]}
    zeile.update(zip(MATRIX_FELDER, werte))
    zeile["stabil"] = bool(
        max(abs(werte[2]), abs(werte[5])) <= kalib.drift_toleranz_px
    )
    return zeile


def schaetze_drift(
    video: Path,
    referenz_frame_index: int,
    config: VisionConfig,
    cv2,
    np,
    runner=None,
    phase=None,
) -> list[dict]:
    """Drift-Tabelle je Keyframe gegen ``referenz_frame_index``.

    Sequentieller Lauf ueber das Video: ``grab()`` fuer die uebersprungenen
    Frames, ``retrieve()`` nur auf den Keyframes im Abstand
    ``kalibrierung.kompensation_intervall_frames``. Das Dekodieren der
    Zwischenframes kostet damit nichts.

    Haltepunkt und Fortschritt je Keyframe (nicht erst am Phasenende, AR-10),
    der Fortschritt nur je vollem Prozentpunkt — nach dem Muster von
    ``tracking._input_hash``. ``runner`` und ``phase`` sind optional, damit
    Gate und Tests dieselbe Funktion ohne Job fahren; ``phase`` ist der Name,
    unter dem der Abbruch gemeldet wird.

    Liefert eine Liste von Zeilen mit ``frame``, ``dx``, ``dy``, den sechs
    Matrix-Werten und ``stabil``. Eine leere Liste heisst: es gab kein
    Feature-Material, gemessen wurde nichts, ``kompensiere`` bleibt Identitaet.
    """
    name = phase or PHASE_NAME
    kalib = config.kalibrierung
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise VideoUnlesbar(
            f"Das Video {Path(video).name} lässt sich für die "
            "Kamerabewegungs-Kompensation nicht öffnen."
        )
    tabelle: list[dict] = []
    try:
        gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        ziel = max(0, referenz_frame_index)
        if gesamt > 0:
            ziel = min(ziel, gesamt - 1)
        if ziel > 0:
            capture.set(cv2.CAP_PROP_POS_FRAMES, ziel)
        ok, referenz = capture.read()
        if not ok or referenz is None:
            raise VideoUnlesbar(
                f"Aus dem Video {Path(video).name} ließ sich der Referenz-Frame "
                f"{ziel} nicht lesen. Die Kamerabewegung ist damit nicht messbar."
            )
        referenz_grau = cv2.cvtColor(referenz, cv2.COLOR_BGR2GRAY)
        punkte = cv2.goodFeaturesToTrack(
            referenz_grau,
            maxCorners=kalib.kompensation_max_punkte,
            qualityLevel=_FEATURE_QUALITAET,
            minDistance=_FEATURE_MIN_ABSTAND,
        )
        if punkte is None or len(punkte) < _MIN_FLUSS_PUNKTE:
            log.warning(
                "Kamerabewegung: der Referenz-Frame %d trägt zu wenig "
                "Struktur für den optischen Fluss. Es wird keine Drift "
                "gemessen, die Kompensation bleibt Identität.",
                ziel,
            )
            return []

        capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
        index = 0
        letzter_prozent = -1
        while True:
            if index % kalib.kompensation_intervall_frames == 0:
                ok, frame = capture.read()
                if not ok or frame is None:
                    break
                tabelle.append(
                    _keyframe(index, frame, referenz_grau, punkte, config, cv2, np)
                )
                if runner is not None:
                    runner.check_cancel(name)
                    if gesamt > 0:
                        prozent = index * 100 // gesamt
                        if prozent > letzter_prozent:
                            letzter_prozent = prozent
                            runner.set_fortschritt(index / gesamt)
            elif not capture.grab():
                break
            index += 1
    finally:
        capture.release()
    if runner is not None:
        runner.set_fortschritt(1.0)
    return tabelle


def _stuetzstellen(drift_tabelle, np):
    """Frames und Affin-Parameter der fitbaren Keyframes, nach Frame sortiert."""
    if drift_tabelle is None:
        return np.empty(0, dtype="float64"), np.empty((0, 6), dtype="float64")
    # Der Job haelt die Tabelle als polars-Frame, um sie zu schreiben; die
    # Rechenkerne arbeiten auf Zeilen-Dicts. Eine Zeile Uebersetzung hier ist
    # billiger als zwei Aufruf-Formen im Job.
    if hasattr(drift_tabelle, "to_dicts"):
        drift_tabelle = drift_tabelle.to_dicts()
    zeilen = [
        zeile
        for zeile in drift_tabelle
        if all(zeile.get(name) is not None for name in MATRIX_FELDER)
    ]
    zeilen.sort(key=lambda zeile: zeile["frame"])
    if not zeilen:
        return np.empty(0, dtype="float64"), np.empty((0, 6), dtype="float64")
    frames = np.asarray([float(zeile["frame"]) for zeile in zeilen], dtype="float64")
    parameter = np.asarray(
        [[float(zeile[name]) for name in MATRIX_FELDER] for zeile in zeilen],
        dtype="float64",
    )
    return frames, parameter


def kompensiere(punkte_px, frame_index, drift_tabelle, np):
    """Bildpunkte auf den Referenz-Frame zurueckrechnen.

    Die Affin-Parameter werden zwischen den benachbarten Keyframes linear
    interpoliert, ausserhalb wird der Randwert gehalten (``np.interp``).
    Keyframes ohne fitbare Transformation stehen mit ``null`` in der Tabelle
    und werden UEBERSPRUNGEN statt als Identitaet gewertet: null heisst
    "nicht gemessen", nicht "keine Drift" (AR-11).

    ``frame_index`` darf ein einzelner Frame oder ein Array mit einem Eintrag
    je Punkt sein — der Aufrufer kompensiert damit eine ganze Tabelle in
    einem Zug. Ohne jede fitbare Zeile bleibt die Kompensation Identitaet.
    """
    punkte = np.asarray(punkte_px, dtype="float64").reshape(-1, 2)
    frames, parameter = _stuetzstellen(drift_tabelle, np)
    if frames.size == 0 or len(punkte) == 0:
        return punkte
    ziel = np.asarray(frame_index, dtype="float64").reshape(-1)
    if ziel.size == 1:
        ziel = np.full(len(punkte), float(ziel[0]), dtype="float64")
    m00, m01, m02, m10, m11, m12 = (
        np.interp(ziel, frames, parameter[:, spalte]) for spalte in range(6)
    )
    x, y = punkte[:, 0], punkte[:, 1]
    return np.column_stack((m00 * x + m01 * y + m02, m10 * x + m11 * y + m12))
