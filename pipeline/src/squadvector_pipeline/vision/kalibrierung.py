"""Feldkalibrierung Bild -> kanonischer Pitch-Frame (Story 8.3A).

Reine Funktionen ohne Job-Rahmen: der Tracking-Job ruft sie nur auf, das
8.3B-Gate faehrt exakt denselben Code. Damit ist die Geometrie ohne Video
testbar, und eine abweichende Aufruf-Signatur zwischen Gate und Job kann
nicht erst im echten Lauf auffallen (Lehre aus dem Auswahl-Gate, 8.2).

Der Weg in vier Schritten:

1. ``sammle_linienpunkte`` — Linien-Segmente ueber alle Stichproben-Frames
   gepoolt, daraus die Schnittpunkte. Die Kamera steht fest (Aufnahme-
   Anforderung), die Homographie ist ueber das Video konstant: die
   Stichproben sind Wiederholungsmessungen derselben Geometrie.
2. ``fitte_homographie`` — Hypothesen ueber die Zuordnung der vier
   aeussersten Schnittpunkte zu Pitch-Linien, bewertet daran, wie viele der
   uebrigen Punkte auf kanonische Landmarken fallen, verfeinert per RANSAC.
3. ``fitte_segmente`` — stueckweise Homographie ueber x-Streifen. Das
   Referenzmaterial ist ein gestitchtes Panorama, eine einzelne globale
   Matrix weicht darauf systematisch ab. ``segmente: 1`` ist der globale
   Fall ueber denselben Codepfad.
4. ``projiziere`` / ``reprojektionsfehler`` — Anwendung und gemessene Guete.

``cv2`` und ``numpy`` kommen als Parameter herein und werden nie auf
Modulebene importiert (AD-6): der Import dieses Moduls zieht nichts
Schweres.
"""

from __future__ import annotations

from pathlib import Path

from squadvector_core.vision import PITCH_BREITE_M, PITCH_LAENGE_M, VisionConfig

from .preflight import (
    _MITTE_Y,
    _STRAFRAUM_HALBBREITE,
    _STRAFRAUM_TIEFE,
    VideoUnlesbar,
    _ecken,
    _fasse_kollineare_zusammen,
    _landmarken,
    _linien_segmente,
    _schnittpunkte,
    _stichproben_positionen,
)

PHASE_NAME = "feldkalibrierung"

# Reine Feldgeometrie, keine Justierschraube: die vier aeussersten
# Schnittpunkte eines Frames sind entweder die Feldecken oder die Ecken des
# Strafraum-Rechtecks. Aus dem Kreuzprodukt beider Paare entstehen die
# Hypothesen, die gegen die Landmarken verifiziert werden.
_HYPOTHESEN_X = (
    (0.0, PITCH_LAENGE_M),
    (_STRAFRAUM_TIEFE, PITCH_LAENGE_M - _STRAFRAUM_TIEFE),
)
_HYPOTHESEN_Y = (
    (0.0, PITCH_BREITE_M),
    (_MITTE_Y - _STRAFRAUM_HALBBREITE, _MITTE_Y + _STRAFRAUM_HALBBREITE),
)

# Eine Homographie braucht vier Punktepaare. Darunter ist nichts zu fitten.
_MIN_PUNKTE = 4


class KalibrierungFehlt(Exception):
    """Das Feld liess sich nicht kalibrieren (deutsche Klartext-Meldung).

    Der Lauf endet hier, statt mit einem schlechten Fit weiterzurechnen:
    falsche Meter sind schlimmer als keine Meter.
    """


# --- Linienpunkte -----------------------------------------------------------


def sammle_linienpunkte(
    video: Path, config: VisionConfig, cv2, np, *, runner=None
) -> tuple[list[tuple[float, float]], dict]:
    """Linien-Schnittpunkte, ueber die Stichproben-Frames gepoolt.

    Frames mit weniger als ``kalibrierung.min_linien_je_frame`` Segmenten
    tragen nichts bei: sie werden verworfen und gezaehlt. Die Segmente der
    uebrigen Frames werden GEPOOLT und erst danach zusammengefasst — so
    kippt eine einzelne von Spielern verdeckte Linie den Fit nicht.

    ``_schnittpunkte`` dedupliziert bereits am Ende, ein zweiter Aufruf von
    ``_dedupliziere`` waere ein no-op.

    Liefert die Punkte und eine Bilanz (Stichproben, gelesene und
    verworfene Frames, Zahl der gepoolten Segmente, Bildmasse). Die
    Bildmasse sind ``None``, wo kein Frame gelesen wurde: null heisst
    unbekannt, nie 0 (AR-11).
    """
    kalib = config.kalibrierung
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened():
        raise VideoUnlesbar(
            f"Das Video {Path(video).name} lässt sich für die Feldkalibrierung "
            "nicht öffnen. Der Voll-Lauf braucht dieselbe Datei, die den "
            "Eignungs-Check bestanden hat."
        )
    gepoolt: list[tuple[float, float, float, float]] = []
    gelesen = 0
    verworfen = 0
    breite = 0
    hoehe = 0
    try:
        gesamt = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        positionen = _stichproben_positionen(gesamt, kalib.stichproben_frames)
        for nummer, position in enumerate(positionen, start=1):
            if runner is not None:
                runner.check_cancel(PHASE_NAME)
                runner.set_fortschritt(nummer / len(positionen))
            if gesamt > 0:
                capture.set(cv2.CAP_PROP_POS_FRAMES, position)
            ok, frame = capture.read()
            if not ok or frame is None:
                continue
            gelesen += 1
            hoehe, breite = frame.shape[:2]
            segmente = _linien_segmente(frame, cv2, np)
            if len(segmente) < kalib.min_linien_je_frame:
                verworfen += 1
                continue
            gepoolt.extend(segmente)
    finally:
        capture.release()

    punkte: list[tuple[float, float]] = []
    if gepoolt and breite and hoehe:
        punkte = _schnittpunkte(_fasse_kollineare_zusammen(gepoolt), breite, hoehe)
    bilanz = {
        "stichproben_frames": len(positionen),
        "frames_gelesen": gelesen,
        "frames_verworfen": verworfen,
        "linien_gepoolt": len(gepoolt),
        "bild_breite": breite or None,
        "bild_hoehe": hoehe or None,
        "schnittpunkte": len(punkte),
    }
    return punkte, bilanz


# --- Homographie ------------------------------------------------------------


def _anwenden(matrix, punkte, np):
    """Homogene Anwendung einer 3x3-Matrix auf (N, 2)-Punkte.

    Ohne cv2, weil ``projiziere`` nur numpy bekommt. Eine entartete
    Homographie (w = 0) liefert NaN statt eines stillen Fantasiewerts.
    """
    homogen = np.column_stack((punkte, np.ones(len(punkte), dtype="float64")))
    roh = homogen @ np.asarray(matrix, dtype="float64").T
    w = roh[:, 2]
    w = np.where(np.abs(w) < 1e-12, np.nan, w)
    return roh[:, :2] / w[:, None]


def _fehler(matrix, korrespondenzen, np) -> float:
    """Mittlerer Reprojektionsfehler einer Matrix in Metern (inf = unbrauchbar)."""
    if not korrespondenzen:
        return float("inf")
    bild = np.asarray([k[0] for k in korrespondenzen], dtype="float64")
    soll = np.asarray([k[1] for k in korrespondenzen], dtype="float64")
    ist = _anwenden(matrix, bild, np)
    abstand = np.hypot(ist[:, 0] - soll[:, 0], ist[:, 1] - soll[:, 1])
    endlich = np.isfinite(abstand)
    return float(abstand[endlich].mean()) if endlich.any() else float("inf")


def _fitte(korrespondenzen, toleranz_px: float, cv2, np):
    """RANSAC-Fit auf allen Korrespondenzen, Rueckgabe Bild -> Pitch.

    Gefittet wird Pitch -> Bild: ``ransacReprojThreshold`` misst im
    ZIELRAUM, und ``kalibrierung.ransac_toleranz_px`` steht in Pixeln. In
    der Gegenrichtung waere die Schwelle stillschweigend Meter. Fuer die
    Projektion wird die Matrix invertiert.
    """
    if len(korrespondenzen) < _MIN_PUNKTE:
        return None
    bild = np.asarray([k[0] for k in korrespondenzen], dtype="float64")
    pitch = np.asarray([k[1] for k in korrespondenzen], dtype="float64")
    try:
        matrix, _ = cv2.findHomography(pitch, bild, cv2.RANSAC, toleranz_px)
    except cv2.error:
        return None
    if matrix is None or not np.all(np.isfinite(matrix)):
        return None
    try:
        invers = np.linalg.inv(matrix)
    except np.linalg.LinAlgError:
        return None
    return invers if np.all(np.isfinite(invers)) else None


def _hypothese(punkte, anker: list[int], x_paar, y_paar, cv2, np):
    """Grobe Matrix aus den vier aeussersten Punkten unter einer Hypothese.

    Bild oben = ferne Seitenlinie (grosses y im Pitch-Frame), Bild unten =
    nahe Seitenlinie — dieselbe Konvention wie ``preflight._homographie_probe``.
    """
    x_lo, x_hi = x_paar
    y_lo, y_hi = y_paar
    bild_ecken = np.asarray([punkte[i] for i in anker], dtype="float32")
    feld_ecken = np.asarray(
        [[x_lo, y_hi], [x_hi, y_hi], [x_hi, y_lo], [x_lo, y_lo]], dtype="float32"
    )
    try:
        matrix = cv2.getPerspectiveTransform(bild_ecken, feld_ecken)
    except cv2.error:
        return None
    if matrix is None or not np.all(np.isfinite(matrix)):
        return None
    return matrix.astype("float64")


def _bewertung(matrix, korrespondenzen, toleranz_m: float, np) -> float:
    """Weiche Trefferzahl einer Hypothese: jeder Treffer zaehlt nach Genauigkeit.

    Eine harte Zaehlung waehlt die falsche Hypothese: die Zuordnung "die
    aeussersten Punkte sind die Strafraum-Ecken" staucht das Feld und schiebt
    damit ZUSAETZLICHE Punkte in die grosszuegige Toleranz, waehrend die
    richtige Zuordnung ihre Punkte exakt trifft. Gewichtet nach Abstand
    gewinnt die exakte Geometrie.
    """
    if not korrespondenzen or toleranz_m <= 0:
        return 0.0
    bild = np.asarray([k[0] for k in korrespondenzen], dtype="float64")
    soll = np.asarray([k[1] for k in korrespondenzen], dtype="float64")
    ist = _anwenden(matrix, bild, np)
    abstand = np.hypot(ist[:, 0] - soll[:, 0], ist[:, 1] - soll[:, 1])
    anteil = np.clip(1.0 - abstand / toleranz_m, 0.0, 1.0)
    return float(np.nansum(anteil))


def _korrespondenzen(punkte, matrix, landmarken, toleranz_m: float, np) -> list:
    """Bildpunkte, die unter ``matrix`` auf eine kanonische Landmarke fallen.

    Je Landmarke haelt nur der naechste Bildpunkt: zwei Punkte auf dieselbe
    Landmarke waeren ein Widerspruch und wuerden den Fit verziehen.
    """
    meter = _anwenden(matrix, punkte, np)
    beste: dict[int, tuple[float, tuple[float, float]]] = {}
    for (px, py), (mx, my) in zip(punkte.tolist(), meter.tolist()):
        if not (np.isfinite(mx) and np.isfinite(my)):
            continue
        abstand = np.hypot(landmarken[:, 0] - mx, landmarken[:, 1] - my)
        index = int(np.argmin(abstand))
        entfernung = float(abstand[index])
        if entfernung > toleranz_m:
            continue
        if index not in beste or entfernung < beste[index][0]:
            beste[index] = (entfernung, (float(px), float(py)))
    return [
        (bild, (float(landmarken[index, 0]), float(landmarken[index, 1])))
        for index, (_, bild) in sorted(beste.items())
    ]


def fitte_homographie(punkte, config: VisionConfig, cv2, np):
    """Beste Hypothese Bild -> Pitch plus ihre haltenden Korrespondenzen.

    Der Preflight nimmt die vier aeussersten Schnittpunkte und BEHAUPTET,
    sie seien die Feldecken. Das reicht fuer "grundsaetzlich kalibrierbar",
    nicht fuer Meter. Hier wird jede Hypothese verifiziert: die uebrigen
    Schnittpunkte werden projiziert und gegen ``preflight._landmarken``
    gemessen, gewinnt die Hypothese mit den meisten Treffern (bei
    Gleichstand die mit dem kleineren Fehler). Die Gewinner-Hypothese wird
    per RANSAC auf allen haltenden Korrespondenzen verfeinert.

    Liefert ``(matrix, korrespondenzen)`` mit Korrespondenzen als
    ``((bild_x, bild_y), (meter_x, meter_y))``. Reissen sie
    ``kalibrierung.min_korrespondenzen``, wirft die Funktion
    ``KalibrierungFehlt``: kein Ergebnis ist besser als ein schlechter Fit.
    """
    kalib = config.kalibrierung
    noetig = kalib.min_korrespondenzen
    if len(punkte) < _MIN_PUNKTE:
        raise KalibrierungFehlt(_fehlt_text(0, noetig, len(punkte)))
    anker = _ecken(punkte, np)
    if len(set(anker)) < _MIN_PUNKTE:
        raise KalibrierungFehlt(
            "Die erkannten Linien-Schnittpunkte bilden keine vier verschiedenen "
            "Ecken (entartete Punktwolke). Ohne vier Eckpunkte lässt sich keine "
            "Homographie ansetzen und der Lauf hätte keine Meter-Positionen."
        )
    feld = np.asarray(punkte, dtype="float64")
    landmarken = np.asarray(_landmarken(), dtype="float64")
    toleranz = config.homographie_reprojektionsfehler_max_meter
    beste = None
    for x_paar in _HYPOTHESEN_X:
        for y_paar in _HYPOTHESEN_Y:
            grob = _hypothese(feld, anker, x_paar, y_paar, cv2, np)
            if grob is None:
                continue
            treffer = _korrespondenzen(feld, grob, landmarken, toleranz, np)
            verfeinert = _fitte(treffer, kalib.ransac_toleranz_px, cv2, np)
            matrix = grob if verfeinert is None else verfeinert
            if verfeinert is not None:
                treffer = _korrespondenzen(feld, verfeinert, landmarken, toleranz, np)
            bewertung = _bewertung(matrix, treffer, toleranz, np)
            if beste is None or bewertung > beste[0]:
                beste = (bewertung, matrix, treffer)
    gefunden = 0 if beste is None else len(beste[2])
    if beste is None or gefunden < noetig:
        raise KalibrierungFehlt(_fehlt_text(gefunden, noetig, len(punkte)))
    return beste[1], beste[2]


def _fehlt_text(gefunden: int, noetig: int, punkte: int) -> str:
    return (
        f"Die Feldkalibrierung fand nur {gefunden} von {noetig} nötigen "
        f"Korrespondenzen zwischen den {punkte} erkannten Linien-Schnittpunkten "
        "und den Landmarken des Spielfelds. Ohne belastbare Homographie gibt es "
        "keine Meter-Positionen; der Lauf endet hier, statt mit einem schlechten "
        "Fit weiterzurechnen."
    )


# --- Stueckweise Homographie ------------------------------------------------


def fitte_segmente(korrespondenzen, global_h, config: VisionConfig, cv2, np) -> dict:
    """Stueckweise Homographie ueber ``kalibrierung.segmente`` x-Streifen.

    Das Referenzmaterial ist ein aus zwei bis drei Kameras gestitchtes
    Panorama: jede Teilkamera hat ihr eigenes Projektionszentrum, eine
    einzelne globale Homographie weicht darauf systematisch ab.
    ``segmente: 1`` ist der globale Fall ueber denselben Codepfad.

    Die Streifengrenzen kommen aus der x-Spanne der Korrespondenzen, nicht
    aus der Bildbreite: nur dort gibt es Belege, und ``projiziere`` haelt
    ausserhalb den Randstreifen.

    Ein Streifen faellt auf die globale Matrix zurueck, wenn er weniger als
    ``min_korrespondenzen_je_segment`` Belege hat, wenn der Fit scheitert
    ODER wenn er auf den eigenen Belegen schlechter ist als die globale
    Matrix. Der letzte Fall ist der Guard gegen einen Streifen, dessen
    Punkte zu eng beieinander liegen: die Matrix passt dann lokal und
    entgleist am Streifenrand.

    Rueckgabe ist JSON-schreibbar (``calibration/kalibrierung.json``) und
    zugleich die Eingabe von ``projiziere``.
    """
    kalib = config.kalibrierung
    global_matrix = np.asarray(global_h, dtype="float64")
    bild_x = np.asarray([k[0][0] for k in korrespondenzen], dtype="float64")
    x_min = float(bild_x.min()) if bild_x.size else 0.0
    x_max = float(bild_x.max()) if bild_x.size else 0.0
    anzahl = max(1, kalib.segmente)
    spanne = max(0.0, x_max - x_min)
    streifen_breite = spanne / anzahl
    ueberlappung = streifen_breite * kalib.segment_ueberlappung_anteil
    eintraege = []
    for index in range(anzahl):
        von = x_min + index * streifen_breite
        bis = x_max if index == anzahl - 1 else x_min + (index + 1) * streifen_breite
        matrix, quelle = global_matrix, "global"
        im_streifen = [
            k
            for k in korrespondenzen
            if von - ueberlappung <= k[0][0] <= bis + ueberlappung
        ]
        if streifen_breite > 0 and len(im_streifen) >= kalib.min_korrespondenzen_je_segment:
            kandidat = _fitte(im_streifen, kalib.ransac_toleranz_px, cv2, np)
            if kandidat is not None and _fehler(kandidat, im_streifen, np) <= _fehler(
                global_matrix, im_streifen, np
            ):
                matrix, quelle = kandidat, "segment"
        eintraege.append(
            {
                "x_von": von,
                "x_bis": bis,
                "matrix": np.asarray(matrix, dtype="float64").tolist(),
                "korrespondenzen": len(im_streifen),
                "quelle": quelle,
            }
        )
    return {
        "segmente": eintraege,
        "ueberlappung_px": ueberlappung,
        "global": global_matrix.tolist(),
    }


def _gewichte(x, eintraege, ueberlappung: float, np):
    """Segment-Gewichte je Bildpunkt: hart ausserhalb, linear in der Ueberlappung.

    Eine harte Segmentgrenze erzeugt einen Positionssprung und damit eine
    Scheingeschwindigkeit, die die Sprint-Zaehlung verfaelscht. Die Baender
    ueberschneiden sich nie: ``segment_ueberlappung_anteil`` ist auf < 0.5
    begrenzt (Loader-Guard).
    """
    anzahl = len(eintraege)
    gewichte = np.zeros((len(x), anzahl), dtype="float64")
    grenzen = [eintrag["x_bis"] for eintrag in eintraege[:-1]]
    index = np.zeros(len(x), dtype="int64")
    for grenze in grenzen:
        index += (x > grenze).astype("int64")
    gewichte[np.arange(len(x)), index] = 1.0
    if ueberlappung > 0:
        for rechts, grenze in enumerate(grenzen, start=1):
            band = np.abs(x - grenze) <= ueberlappung
            if not band.any():
                continue
            anteil = np.clip(
                (x[band] - (grenze - ueberlappung)) / (2.0 * ueberlappung), 0.0, 1.0
            )
            gewichte[band] = 0.0
            gewichte[band, rechts - 1] = 1.0 - anteil
            gewichte[band, rechts] = anteil
    return gewichte


def _projiziere(punkte_px, kalibrierung: dict, np, *, klemmen: bool):
    punkte = np.asarray(punkte_px, dtype="float64").reshape(-1, 2)
    eintraege = kalibrierung["segmente"]
    projiziert = np.stack(
        [_anwenden(eintrag["matrix"], punkte, np) for eintrag in eintraege]
    )
    gewichte = _gewichte(
        punkte[:, 0], eintraege, float(kalibrierung.get("ueberlappung_px", 0.0)), np
    )
    meter = np.einsum("snk,ns->nk", projiziert, gewichte)
    if klemmen:
        meter[:, 0] = np.clip(meter[:, 0], 0.0, PITCH_LAENGE_M)
        meter[:, 1] = np.clip(meter[:, 1], 0.0, PITCH_BREITE_M)
    return meter


def projiziere(punkte_px, kalibrierung: dict, np):
    """Bildpunkte -> Meter im kanonischen Pitch-Frame (Ursprung unten links).

    Das Segment kommt aus der Bild-x-Koordinate, in der Ueberlappungszone
    wird zwischen beiden Nachbarn linear gemischt. Das Ergebnis ist auf
    ``[0, PITCH_LAENGE_M] x [0, PITCH_BREITE_M]`` geklemmt: eine Position
    ausserhalb des Feldes ist ein Mess- und kein Spielereignis.
    """
    return _projiziere(punkte_px, kalibrierung, np, klemmen=True)


def reprojektionsfehler(korrespondenzen, kalibrierung: dict, np) -> float | None:
    """Mittlerer Abstand der projizierten Korrespondenzen zu ihrer Landmarke, in Metern.

    Bewusst UNGEKLEMMT: das Klemmen von ``projiziere`` wuerde einen groben
    Fehlfit auf den Feldrand ziehen und die gemessene Guete schoenen.
    ``None``, wo nichts zu messen war (AR-11).
    """
    if not korrespondenzen:
        return None
    bild = [k[0] for k in korrespondenzen]
    soll = np.asarray([k[1] for k in korrespondenzen], dtype="float64")
    ist = _projiziere(bild, kalibrierung, np, klemmen=False)
    abstand = np.hypot(ist[:, 0] - soll[:, 0], ist[:, 1] - soll[:, 1])
    endlich = np.isfinite(abstand)
    if not endlich.any():
        return None
    return float(abstand[endlich].mean())
