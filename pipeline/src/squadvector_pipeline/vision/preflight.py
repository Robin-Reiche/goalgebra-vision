"""Pre-Flight-Eignungs-Check (Story 8.1, AC-3 bis AC-5).

Modellfrei ueber klassische Bildverarbeitung: keine Abhaengigkeit zur
Detektionsmodell-Wahl aus Story 8.2. Gemessen werden genau zwei Kriterien:

1. **Feldlinien** — in ``stichproben_frames`` gleichverteilten Frames wird
   die Zahl der Linien-Segmente auf der Rasenflaeche gezaehlt (HSV-Maske,
   Canny, HoughLinesP, nahezu kollineare Segmente zusammengefasst). Ein
   Frame gilt als linienreich ab ``min_feldlinien`` Segmenten.
2. **Probe-Homographie** — auf dem linienreichsten Frame werden die
   Schnittpunkte der erkannten Linien gebildet und ueber die vier
   aeussersten Punkte auf die Feldecken (105 x 68 m, AR-14) abgebildet.
   Jeder weitere Schnittpunkt, der nach der Projektion nahe genug an einer
   kanonischen Pitch-Landmarke liegt, zaehlt als Treffer.

Der Check prueft "grundsaetzlich kalibrierbar", nicht "kalibriert gut" —
die Homographie wird nach der Messung verworfen, die echte
Panorama-Kalibrierung ist Story 8.3A. Bewusst NICHT geprueft werden
Seitenverhaeltnis, Aufloesung und Einzelkamera-Geometrie: das
Referenzvideo ist ein gestitchtes 2-3-Kamera-Panorama.

Der Job schreibt seinen Befund nach ``preflight/befund.json`` und seinen
Zustand nach ``status.json``, NIE in ``data/app.db`` (AR-6): die API zieht
die Analyse-Zeile daraus nach.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from squadvector_core.jobs import (
    LOCK_DOMAIN_VISION,
    LOG_FILENAME,
    JobsConfig,
    JobStatusError,
    job_dir,
    utc_now_iso,
)
from squadvector_core.vision import (
    BEFUND_FILENAME,
    INPUT_DIRNAME,
    PITCH_BREITE_M,
    PITCH_LAENGE_M,
    PREFLIGHT_DIRNAME,
    VisionConfig,
    VisionConfigError,
    analyse_dir,
)

from ..jobs import PipelineLockError, pipeline_lock
from ..jobs.runner import JobCancelled, JobRunner
from ..refresh import _stderr_targets

log = logging.getLogger("squadvector.vision")

JOB_TYPE = "cv-preflight"

# Kanonische Kreuzungspunkte des Feldlinien-Layouts (Meter, Ursprung linke
# untere Ecke). Gegen diese Liste wird jeder projizierte Schnittpunkt
# gemessen: liegt er nahe genug an einer Landmarke, haelt die Korrespondenz.
_STRAFRAUM_TIEFE, _STRAFRAUM_HALBBREITE = 16.5, 20.16
_TORRAUM_TIEFE, _TORRAUM_HALBBREITE = 5.5, 9.16
_MITTE_Y = PITCH_BREITE_M / 2.0


def _landmarken() -> list[tuple[float, float]]:
    punkte: list[tuple[float, float]] = [
        (0.0, 0.0),
        (PITCH_LAENGE_M, 0.0),
        (0.0, PITCH_BREITE_M),
        (PITCH_LAENGE_M, PITCH_BREITE_M),
        (PITCH_LAENGE_M / 2.0, 0.0),
        (PITCH_LAENGE_M / 2.0, PITCH_BREITE_M),
    ]
    for grundlinie, richtung in ((0.0, 1.0), (PITCH_LAENGE_M, -1.0)):
        for tiefe, halbbreite in (
            (_STRAFRAUM_TIEFE, _STRAFRAUM_HALBBREITE),
            (_TORRAUM_TIEFE, _TORRAUM_HALBBREITE),
        ):
            fern = grundlinie + richtung * tiefe
            for versatz in (-halbbreite, halbbreite):
                punkte.append((grundlinie, _MITTE_Y + versatz))
                punkte.append((fern, _MITTE_Y + versatz))
    return punkte


# --- Bildverarbeitung (cv2/numpy erst im Aufruf importiert) -----------------

# Gruenbereich grosszuegig: Kunstrasen, Flutlicht und Tagesaufnahmen
# unterscheiden sich stark im Farbton.
RASEN_HSV_UNTEN = (25, 40, 40)
RASEN_HSV_OBEN = (95, 255, 255)


def rasen_maske(frame, cv2):
    """Binaere Rasen-Maske eines BGR-Frames (255 = Rasen).

    Eine Quelle fuer beide Nutzer: der Preflight maskiert damit die
    Kantensuche, der Tracking-Job filtert damit Feld-Akteure und verwirft
    Rasenpixel aus dem Torso-Ausschnitt (Story 8.2, E-6/E-7).
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    return cv2.inRange(hsv, RASEN_HSV_UNTEN, RASEN_HSV_OBEN)


def _linien_segmente(frame, cv2, np) -> list[tuple[float, float, float, float]]:
    """Linien-Segmente auf der Rasenflaeche, nahezu kollineare zusammengefasst."""
    rasen = rasen_maske(frame, cv2)
    rasen = cv2.dilate(rasen, np.ones((9, 9), np.uint8), iterations=1)
    grau = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    kanten = cv2.Canny(cv2.GaussianBlur(grau, (5, 5), 0), 50, 150)
    kanten = cv2.bitwise_and(kanten, kanten, mask=rasen)
    hoehe, breite = grau.shape[:2]
    min_laenge = max(30, int(min(hoehe, breite) * 0.12))
    roh = cv2.HoughLinesP(
        kanten,
        rho=1,
        theta=np.pi / 180.0,
        threshold=60,
        minLineLength=min_laenge,
        maxLineGap=int(min_laenge * 0.5),
    )
    if roh is None:
        return []
    segmente = [tuple(float(v) for v in linie[0]) for linie in roh]
    return _fasse_kollineare_zusammen(segmente)


def _normale(segment: tuple[float, float, float, float]) -> tuple[float, float, float]:
    """Linie als normierte Gerade (a, b, c) mit a*x + b*y + c = 0."""
    x1, y1, x2, y2 = segment
    a, b = y2 - y1, x1 - x2
    norm = (a * a + b * b) ** 0.5 or 1.0
    a, b = a / norm, b / norm
    if a < 0 or (a == 0 and b < 0):  # Vorzeichen vereinheitlichen
        a, b = -a, -b
    return a, b, -(a * x1 + b * y1)


def _fasse_kollineare_zusammen(
    segmente: list[tuple[float, float, float, float]],
    *,
    winkel_toleranz: float = 0.05,
    abstand_toleranz: float = 12.0,
) -> list[tuple[float, float, float, float]]:
    """Doppelt erkannte Linien (beide Kanten eines Strichs) zaehlen einmal."""
    behalten: list[tuple[tuple[float, float, float], tuple[float, float, float, float]]] = []
    for segment in sorted(
        segmente,
        key=lambda s: -((s[2] - s[0]) ** 2 + (s[3] - s[1]) ** 2),
    ):
        a, b, c = _normale(segment)
        doppelt = False
        for (a2, b2, c2), _ in behalten:
            if abs(a - a2) + abs(b - b2) < winkel_toleranz and abs(c - c2) < abstand_toleranz:
                doppelt = True
                break
        if not doppelt:
            behalten.append(((a, b, c), segment))
    return [segment for _, segment in behalten]


def _schnittpunkte(segmente, breite: int, hoehe: int) -> list[tuple[float, float]]:
    """Schnittpunkte hinreichend verschiedener Linien innerhalb des Bildes."""
    geraden = [_normale(s) for s in segmente]
    punkte: list[tuple[float, float]] = []
    for i in range(len(geraden)):
        a1, b1, c1 = geraden[i]
        for j in range(i + 1, len(geraden)):
            a2, b2, c2 = geraden[j]
            nenner = a1 * b2 - a2 * b1
            if abs(nenner) < 0.2:  # nahezu parallel: Schnittpunkt unbrauchbar
                continue
            x = (b1 * c2 - b2 * c1) / nenner
            y = (c1 * a2 - c2 * a1) / nenner
            if -0.05 * breite <= x <= 1.05 * breite and -0.05 * hoehe <= y <= 1.05 * hoehe:
                punkte.append((x, y))
    return _dedupliziere(punkte)


def _dedupliziere(
    punkte: list[tuple[float, float]], *, radius: float = 12.0
) -> list[tuple[float, float]]:
    behalten: list[tuple[float, float]] = []
    for x, y in punkte:
        if all((x - bx) ** 2 + (y - by) ** 2 > radius * radius for bx, by in behalten):
            behalten.append((x, y))
    return behalten


def _ecken(punkte, np) -> list[int]:
    """Indizes der Bild-Ecken: oben-links, oben-rechts, unten-rechts, unten-links."""
    feld = np.asarray(punkte, dtype="float64")
    summe = feld[:, 0] + feld[:, 1]
    differenz = feld[:, 0] - feld[:, 1]
    return [
        int(np.argmin(summe)),
        int(np.argmax(differenz)),
        int(np.argmax(summe)),
        int(np.argmin(differenz)),
    ]


def _homographie_probe(
    punkte, config: VisionConfig, cv2, np
) -> tuple[int, float | None, int | None]:
    """Haltende Korrespondenzen, ihr mittlerer Fehler (Meter) und die Zahl der geprueften Punkte.

    Die vier aeussersten Schnittpunkte werden auf die Feldecken abgebildet
    (Kamera an der Mittellinie, Vollfeld im Bild — genau die dokumentierten
    Aufnahme-Anforderungen). Jeder weitere Schnittpunkt wird projiziert und
    gegen die naechste kanonische Landmarke gemessen.

    Diese vier Ankerpunkte werden vor der Trefferzaehlung ausgeschlossen: sie
    bilden per Konstruktion exakt auf die Feldecken ab und wuerden das
    Kriterium sonst allein erfuellen. Gezaehlt werden nur die uebrigen
    Punkte, die eine Landmarke innerhalb der Toleranz treffen: Schnittpunkte
    verlaengerter Linien liegen oft weit ausserhalb des Feldes und wuerden
    einen Mittelwert ueber ALLE Punkte auch bei perfekter Geometrie nach
    oben ziehen.

    Bleiben nach dem Ausschluss keine Punkte uebrig, war nichts zu messen: das
    Kriterium ist nicht bewertbar und faellt durch.

    Die Zahl der geprueften Punkte ist None, wo gar keine Messung stattfand
    (zu wenige Punkte, entartete Punktwolke, Transformation nicht fitbar):
    null heisst unbekannt, nie 0 (AR-11).
    """
    if len(punkte) < 4:
        return 0, None, None
    anker = _ecken(punkte, np)
    anker_menge = set(anker)
    if len(anker_menge) < 4:  # entartete Punktwolke, keine vier echten Ecken
        return 0, None, None
    rest = [p for i, p in enumerate(punkte) if i not in anker_menge]
    if not rest:
        return 0, None, None
    bild_ecken = np.asarray([punkte[i] for i in anker], dtype="float32")
    # Bild oben = ferne Seitenlinie (y = 68), Bild unten = nahe (y = 0).
    feld_ecken = np.asarray(
        [
            [0.0, PITCH_BREITE_M],
            [PITCH_LAENGE_M, PITCH_BREITE_M],
            [PITCH_LAENGE_M, 0.0],
            [0.0, 0.0],
        ],
        dtype="float32",
    )
    try:
        matrix = cv2.getPerspectiveTransform(bild_ecken, feld_ecken)
    except cv2.error:
        return 0, None, None
    if matrix is None or not np.all(np.isfinite(matrix)):
        return 0, None, None
    projiziert = cv2.perspectiveTransform(
        np.asarray([rest], dtype="float64"), matrix.astype("float64")
    )[0]
    landmarken = np.asarray(_landmarken(), dtype="float64")
    treffer = []
    for x, y in projiziert:
        if not (np.isfinite(x) and np.isfinite(y)):
            continue
        abstand = float(np.min(np.hypot(landmarken[:, 0] - x, landmarken[:, 1] - y)))
        if abstand <= config.homographie_reprojektionsfehler_max_meter:
            treffer.append(abstand)
    if not treffer:
        return 0, None, len(rest)
    return len(treffer), float(sum(treffer) / len(treffer)), len(rest)


# --- Job -------------------------------------------------------------------


def _finde_video(verzeichnis: Path) -> Path | None:
    eingang = verzeichnis / INPUT_DIRNAME
    if not eingang.is_dir():
        return None
    dateien = sorted(p for p in eingang.iterdir() if p.is_file())
    return dateien[0] if dateien else None


def _schreibe_befund(verzeichnis: Path, befund: dict) -> None:
    """Atomar wie core.jobs.write_status: Temp-Datei im Zielordner, dann rename."""
    ziel_ordner = verzeichnis / PREFLIGHT_DIRNAME
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    ziel = ziel_ordner / BEFUND_FILENAME
    tmp = ziel.with_name(f".{BEFUND_FILENAME}.tmp-{os.getpid()}-{os.urandom(2).hex()}")
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(befund, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, ziel)


def _messe(video: Path, config: VisionConfig, runner: JobRunner, cv2, np) -> dict:
    """Fuehrt die Messung durch und liefert den Befund (AC-3 Kriterien)."""
    runner.set_phase("video oeffnen")
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise VideoUnlesbar(
            f"Das Video {video.name} laesst sich nicht oeffnen. Bitte eine "
            "unbeschaedigte Datei in einem der erlaubten Formate hochladen."
        )
    try:
        gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        runner.set_phase("stichproben")
        positionen = _stichproben_positionen(gesamt, config.stichproben_frames)
        linienreiche = 0
        bester_frame_linien: list = []
        bester_wert = -1
        bester_bild_masse = (0, 0)
        gelesen = 0
        for nummer, position in enumerate(positionen, start=1):
            runner.check_cancel(f"stichprobe {nummer}/{len(positionen)}")
            if gesamt > 0:
                capture.set(cv2.CAP_PROP_POS_FRAMES, position)
            ok, frame = capture.read()
            if not ok or frame is None:
                continue
            gelesen += 1
            if nummer == 1:
                runner.set_phase("linien")
            segmente = _linien_segmente(frame, cv2, np)
            if len(segmente) >= config.min_feldlinien:
                linienreiche += 1
            if len(segmente) > bester_wert:
                bester_wert = len(segmente)
                bester_frame_linien = segmente
                bester_bild_masse = frame.shape[1], frame.shape[0]
        if gelesen == 0:
            raise VideoUnlesbar(
                f"Aus dem Video {video.name} liess sich kein einziges Bild lesen. "
                "Bitte die Datei pruefen und erneut hochladen."
            )
    finally:
        capture.release()

    runner.check_cancel("homographie")
    runner.set_phase("homographie")
    treffer, fehler, kandidaten = 0, None, None
    if bester_frame_linien:
        breite, hoehe = bester_bild_masse
        punkte = _schnittpunkte(bester_frame_linien, breite, hoehe)
        treffer, fehler, kandidaten = _homographie_probe(punkte, config, cv2, np)

    runner.set_phase("befund")
    # Kuerzere Videos liefern weniger verschiedene Stichproben-Positionen als
    # stichproben_frames. Die Schwelle bleibt trotzdem stehen: sie zu senken
    # hiesse, ein einziger linienreicher Frame traegt das ganze Kriterium.
    # Zu wenig verschiedenes Material heisst nicht bewertbar, also nicht geeignet.
    noetige_frames = config.min_frames_mit_feldlinien
    linien_erfuellt = linienreiche >= noetige_frames
    # Der Fehler-Mittelwert liegt per Konstruktion unter der Toleranz (nur
    # haltende Korrespondenzen zaehlen): das Kriterium ist ihre Anzahl.
    homographie_erfuellt = treffer >= config.homographie_min_treffer and fehler is not None
    # AR-11: null heisst unbekannt, nie 0. kandidaten is None markiert die
    # Zweige, in denen ueberhaupt keine Messung stattgefunden hat.
    if fehler is not None:
        homographie_gemessen = round(fehler, 2)
    else:
        homographie_gemessen = None if kandidaten is None else treffer
    return {
        "geeignet": bool(linien_erfuellt and homographie_erfuellt),
        "geprueft_utc": utc_now_iso(),
        "kriterien": [
            {
                "name": "feldlinien",
                "erfuellt": bool(linien_erfuellt),
                "gemessen": linienreiche,
                "schwelle": noetige_frames,
                "einheit": "Frames mit ausreichend Feldlinien",
                "erklaerung": _linien_erklaerung(
                    linienreiche, gelesen, noetige_frames, config, linien_erfuellt
                ),
            },
            {
                # Ohne fitbare Homographie gibt es keinen Reprojektionsfehler.
                # Statt einer leeren Wertezeile (AC-4 verlangt Wert UND
                # Schwelle) berichtet dieser Pfad die haltenden Korrespondenzen
                # gegen homographie_min_treffer.
                "name": "homographie",
                "erfuellt": bool(homographie_erfuellt),
                "gemessen": homographie_gemessen,
                "schwelle": (
                    config.homographie_min_treffer
                    if fehler is None
                    else config.homographie_reprojektionsfehler_max_meter
                ),
                "einheit": (
                    "Schnittpunkte auf Feld-Landmarken"
                    if fehler is None
                    else "Meter mittlerer Reprojektionsfehler"
                ),
                "erklaerung": _homographie_erklaerung(treffer, fehler, kandidaten, config),
            },
        ],
    }


def _stichproben_positionen(gesamt: int, anzahl: int) -> list[int]:
    """Gleichverteilte, verschiedene Frame-Positionen, ohne bekannte Laenge der Reihe nach.

    Bei kurzen Videos fallen mehrere Positionen auf denselben Frame. Solche
    Duplikate fliegen raus, sonst zaehlte ein einziger Frame mehrfach in
    min_frames_mit_feldlinien.
    """
    if gesamt <= 0:
        return list(range(anzahl))
    schritt = max(1, gesamt // (anzahl + 1))
    return sorted({min(gesamt - 1, schritt * (i + 1)) for i in range(anzahl)})


def _linien_erklaerung(
    linienreiche: int, stichproben: int, noetig: int, config: VisionConfig, erfuellt: bool
) -> str:
    if stichproben < noetig:
        return (
            f"Das Video liefert nur {stichproben} verschiedene Stichproben-Frames, "
            f"nötig sind {noetig}. So wenig verschiedenes Material lässt sich nicht "
            "auf Feldlinien beurteilen."
        )
    if erfuellt:
        return (
            f"{linienreiche} von {stichproben} Stichproben-Frames zeigen mindestens "
            f"{config.min_feldlinien} Feldlinien, nötig sind {noetig}."
        )
    return (
        f"Nur {linienreiche} von {stichproben} Stichproben-Frames zeigen mindestens "
        f"{config.min_feldlinien} Feldlinien, nötig sind {noetig}. Für die "
        "Feldkalibrierung reicht das voraussichtlich nicht."
    )


def _komma(wert: float) -> str:
    """Deutsche Dezimalstelle für die hier vorgebauten Erklärungstexte.

    Zahlen formatiert sonst ausschließlich das Frontend (AD-7), diese Sätze
    kommen aber fertig aus dem Backend und dürfen keinen englischen Punkt zeigen.
    """
    return f"{wert:.1f}".replace(".", ",")


def _homographie_erklaerung(
    treffer: int, fehler: float | None, kandidaten: int | None, config: VisionConfig
) -> str:
    if kandidaten is None:
        return (
            "Im linienreichsten Frame ließ sich keine Probe-Homographie ansetzen: es "
            "fehlen genügend unabhängige Linien-Schnittpunkte. Das Kriterium ist an "
            "diesem Video nicht bewertbar."
        )
    if fehler is None:
        return (
            f"Von {kandidaten} unabhängigen Linien-Schnittpunkten passt keiner auf eine "
            f"Feld-Landmarke (Toleranz "
            f"{_komma(config.homographie_reprojektionsfehler_max_meter)} m), nötig sind "
            f"{config.homographie_min_treffer}. Ohne erkennbare Feldgeometrie ist die "
            "spätere Kalibrierung unwahrscheinlich."
        )
    if treffer < config.homographie_min_treffer:
        return (
            f"Nur {treffer} Linien-Schnittpunkte passen auf Feld-Landmarken "
            f"(Toleranz {_komma(config.homographie_reprojektionsfehler_max_meter)} m), "
            f"nötig sind {config.homographie_min_treffer}. Die erkannte Geometrie "
            "passt nicht gut genug auf ein Spielfeld."
        )
    return (
        f"Eine Probe-Homographie ließ sich fitten: {treffer} Schnittpunkte passen "
        f"im Mittel auf {_komma(fehler)} m genau auf Feld-Landmarken."
    )


class VideoUnlesbar(Exception):
    """Das Video laesst sich nicht oeffnen oder liefert keine Bilder (deutscher Text)."""


def run_preflight(
    data_dir: Path,
    jobs_config: JobsConfig,
    vision_config: VisionConfig,
    *,
    job_id: str,
    analyse_id: str,
) -> int:
    """Fuehrt den Preflight-Job aus (CLI-Prozess = Job-Prozess, AD-6).

    Exit-Codes: 0 succeeded, 1 failed/cancelled, 2 Aufruf-Fehler.
    """
    import cv2
    import numpy as np

    try:
        job_dir(data_dir, job_id)  # validiert das ID-Muster (Pfad-Guard)
        verzeichnis = analyse_dir(data_dir, analyse_id)
    except (JobStatusError, VisionConfigError) as exc:
        print(str(exc), file=sys.stderr)
        return 2

    runner = JobRunner(
        data_dir,
        job_id,
        job_type=JOB_TYPE,
        source_names=[],
        heartbeat_seconds=jobs_config.heartbeat_seconds,
        pid=os.getpid(),
    )
    if not _stderr_targets(runner.job_dir / LOG_FILENAME):
        runner.attach_log_file()
    runner.start()
    log.info("Preflight-Job %s gestartet (PID %d, Analyse %s).", job_id, os.getpid(), analyse_id)

    try:
        with pipeline_lock(data_dir, owner=f"job:{job_id}", domain=LOCK_DOMAIN_VISION):
            runner.set_running("video oeffnen")
            video = _finde_video(verzeichnis)
            if video is None:
                raise VideoUnlesbar(
                    "Zu dieser Analyse liegt keine Videodatei mehr vor. Bitte die "
                    "Analyse löschen und das Video erneut hochladen."
                )
            befund = _messe(video, vision_config, runner, cv2, np)
            _schreibe_befund(verzeichnis, befund)
    except PipelineLockError as exc:
        runner.finish_failed(str(exc))
        print(str(exc), file=sys.stderr)
        return 1
    except JobCancelled as exc:
        message = f"{exc} Das hochgeladene Video bleibt erhalten."
        runner.finish_cancelled(message)
        log.info("Preflight-Job %s abgebrochen: %s", job_id, message)
        print(message)
        return 1
    except VideoUnlesbar as exc:
        runner.finish_failed(str(exc))
        log.error("Preflight-Job %s: %s", job_id, exc)
        print(str(exc), file=sys.stderr)
        return 1
    except (JobStatusError, VisionConfigError, OSError, cv2.error) as exc:
        message = f"Eignungs-Check fehlgeschlagen: {exc}"
        runner.finish_failed(message)
        log.error("Preflight-Job %s: %s", job_id, message)
        print(message, file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - der Job-Endzustand ist der Kern
        # des Kontrakts (AD-6): auch ein unerwarteter Fehler darf nie ein
        # eingefrorenes running/queued in status.json hinterlassen.
        message = f"Eignungs-Check unerwartet fehlgeschlagen ({type(exc).__name__}): {exc}"
        runner.finish_failed(message)
        log.exception("Preflight-Job %s: %s", job_id, message)
        print(message, file=sys.stderr)
        return 1

    message = (
        "Eignungs-Check abgeschlossen: das Video ist geeignet."
        if befund["geeignet"]
        else "Eignungs-Check abgeschlossen: mindestens ein Kriterium ist unterschritten."
    )
    runner.finish_succeeded(message)
    log.info("Preflight-Job %s: %s", job_id, message)
    print(message)
    return 0
