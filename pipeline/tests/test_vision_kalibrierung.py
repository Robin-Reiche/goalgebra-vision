"""Feldkalibrierung Bild -> kanonischer Pitch-Frame (Story 8.3A).

Ground Truth ist das synthetische Feld aus ``test_vision_preflight._feld_frame``:
frontal projiziert mit exakt bekannter Meter->Pixel-Abbildung. Damit ist
messbar, ob die gefittete Homographie bekannte Feldpunkte trifft — nicht nur,
ob sich ueberhaupt eine fitten liess.
"""

import dataclasses

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from squadvector_core import vision  # noqa: E402
from squadvector_pipeline.vision import kalibrierung as kalib  # noqa: E402
from squadvector_pipeline.vision.preflight import (  # noqa: E402
    _fasse_kollineare_zusammen,
    _linien_segmente,
    _schnittpunkte,
)

from test_vision_preflight import (  # noqa: E402
    BREITE,
    HOEHE,
    _feld_frame,
    _schreibe_video,
    vision_config,
)

# Die Zeichen-Geometrie von _feld_frame: derselbe Rand, dieselbe Spiegelung.
# Sie ist die Ground Truth, gegen die der Fit gemessen wird.
X0, Y0 = 60, 40
X1, Y1 = BREITE - 60, HOEHE - 40
LAENGE_PX, BREITE_PX = X1 - X0, Y1 - Y0


def _px(meter_x: float, meter_y: float) -> tuple[float, float]:
    return (
        X0 + meter_x / vision.PITCH_LAENGE_M * LAENGE_PX,
        Y1 - meter_y / vision.PITCH_BREITE_M * BREITE_PX,
    )


def _mit_segmenten(anzahl: int, **weitere):
    config = vision_config()
    return vision_config(
        kalibrierung=dataclasses.replace(
            config.kalibrierung, segmente=anzahl, **weitere
        )
    )


def _punkte():
    """Linien-Schnittpunkte des synthetischen Feldes."""
    segmente = _linien_segmente(_feld_frame(True), cv2, np)
    return _schnittpunkte(_fasse_kollineare_zusammen(segmente), BREITE, HOEHE)


def _kalibriere(anzahl_segmente: int = 1):
    config = _mit_segmenten(anzahl_segmente)
    matrix, korrespondenzen = kalib.fitte_homographie(_punkte(), config, cv2, np)
    return kalib.fitte_segmente(korrespondenzen, matrix, config, cv2, np), korrespondenzen


# Bekannte Feldpunkte quer ueber den Pitch, Ecken und Mitte eingeschlossen.
PROBEN = (
    (0.0, 0.0),
    (105.0, 68.0),
    (52.5, 34.0),
    (16.5, 13.84),
    (88.5, 54.16),
    (26.0, 20.0),
    (80.0, 50.0),
)


def test_homographie_trifft_bekannte_feldpunkte_unter_einem_meter():
    kalibrierung, _ = _kalibriere()
    ist = kalib.projiziere([_px(x, y) for x, y in PROBEN], kalibrierung, np)
    for (soll_x, soll_y), (x, y) in zip(PROBEN, ist):
        assert np.hypot(x - soll_x, y - soll_y) < 1.0, (soll_x, soll_y, x, y)


def test_reprojektionsfehler_wird_in_metern_berichtet():
    kalibrierung, korrespondenzen = _kalibriere()
    fehler = kalib.reprojektionsfehler(korrespondenzen, kalibrierung, np)
    # Auf dem verzerrungsfreien Testfeld bleibt der Fehler deutlich unter einem
    # Meter. Gemessen wird in Metern, nicht in Pixeln.
    assert 0.0 <= fehler < 1.0
    assert kalib.reprojektionsfehler([], kalibrierung, np) is None


def test_hypothese_trifft_die_feldecken_und_nicht_den_strafraum():
    """Die aeussersten Schnittpunkte sind hier die Feldecken.

    Die Gegenhypothese (Strafraum-Ecken) staucht das Feld und schoebe dadurch
    MEHR Punkte in die grosszuegige Landmarken-Toleranz. Eine harte
    Trefferzaehlung waehlte sie deshalb — die gewichtete nicht.
    """
    kalibrierung, _ = _kalibriere()
    ecke = kalib.projiziere([_px(0.0, 0.0)], kalibrierung, np)[0]
    assert abs(ecke[1] - 0.0) < 1.0


def test_zu_wenige_korrespondenzen_liefern_kein_ergebnis():
    """Kein Ergebnis ist besser als ein schlechter Fit: der Lauf endet failed."""
    rechteck = [(0.0, 0.0), (900.0, 0.0), (900.0, 600.0), (0.0, 600.0)]
    with pytest.raises(kalib.KalibrierungFehlt) as fehler:
        kalib.fitte_homographie(rechteck, vision_config(), cv2, np)
    text = str(fehler.value)
    assert "8" in text and "Korrespondenzen" in text

    with pytest.raises(kalib.KalibrierungFehlt):
        kalib.fitte_homographie([(0.0, 0.0), (10.0, 5.0)], vision_config(), cv2, np)


def test_ein_segment_und_drei_segmente_liefern_dasselbe():
    """Das Testfeld ist verzerrungsfrei; die Stueckelung darf nichts aendern."""
    global_kalibrierung, _ = _kalibriere(1)
    stueckweise, _ = _kalibriere(3)
    assert len(stueckweise["segmente"]) == 3
    gitter_x, gitter_y = np.meshgrid(
        np.linspace(X0, X1, 40), np.linspace(Y0, Y1, 30)
    )
    proben = np.column_stack((gitter_x.ravel(), gitter_y.ravel()))
    eins = kalib.projiziere(proben, global_kalibrierung, np)
    drei = kalib.projiziere(proben, stueckweise, np)
    assert np.hypot(eins[:, 0] - drei[:, 0], eins[:, 1] - drei[:, 1]).max() < 1.0


def test_projiziere_klemmt_auf_den_pitch_frame():
    kalibrierung, _ = _kalibriere()
    ist = kalib.projiziere([(-5000.0, -5000.0), (5000.0, 5000.0)], kalibrierung, np)
    assert (ist[:, 0] >= 0.0).all() and (ist[:, 0] <= vision.PITCH_LAENGE_M).all()
    assert (ist[:, 1] >= 0.0).all() and (ist[:, 1] <= vision.PITCH_BREITE_M).all()


def _frontale_matrix(versatz_m: float) -> list[list[float]]:
    """Bild -> Pitch, frontal, mit einem Versatz in x (Meter)."""
    sx = vision.PITCH_LAENGE_M / LAENGE_PX
    sy = -vision.PITCH_BREITE_M / BREITE_PX
    return [
        [sx, 0.0, -X0 * sx + versatz_m],
        [0.0, sy, -Y1 * sy],
        [0.0, 0.0, 1.0],
    ]


def test_ueberlappung_mischt_ohne_sprung():
    """Eine harte Segmentgrenze erzeugt eine Scheingeschwindigkeit.

    Beide Segmente unterscheiden sich hier um volle 2 m. Ohne Mischung
    saehe die Bahn an der Grenze einen 2-m-Sprung; mit linearer Mischung
    bleibt der Schritt je Pixel nahe am reinen Massstab.
    """
    mitte = (X0 + X1) / 2.0
    kalibrierung = {
        "segmente": [
            {"x_von": X0, "x_bis": mitte, "matrix": _frontale_matrix(0.0)},
            {"x_von": mitte, "x_bis": X1, "matrix": _frontale_matrix(2.0)},
        ],
        "ueberlappung_px": 42.0,
    }
    xs = np.arange(float(X0), float(X1), 1.0)
    bahn = kalib.projiziere(
        np.column_stack((xs, np.full_like(xs, 300.0))), kalibrierung, np
    )
    schritte = np.abs(np.diff(bahn[:, 0]))
    massstab = vision.PITCH_LAENGE_M / LAENGE_PX
    assert schritte.max() < massstab + 0.1


def test_sammle_linienpunkte_poolt_ueber_die_stichproben(tmp_path):
    video = tmp_path / "feld.mp4"
    _schreibe_video(video, mit_linien=True, frames=30)
    punkte, bilanz = kalib.sammle_linienpunkte(video, vision_config(), cv2, np)
    assert bilanz["frames_verworfen"] == 0
    assert bilanz["frames_gelesen"] == bilanz["stichproben_frames"]
    assert bilanz["bild_breite"] == BREITE and bilanz["bild_hoehe"] == HOEHE
    assert bilanz["schnittpunkte"] == len(punkte) > 8
    # Der Pool traegt die Segmente aller Stichproben-Frames.
    assert bilanz["linien_gepoolt"] > bilanz["frames_gelesen"]
    matrix, korrespondenzen = kalib.fitte_homographie(punkte, vision_config(), cv2, np)
    assert matrix is not None and len(korrespondenzen) >= 8


def test_frames_ohne_linien_werden_verworfen_und_gezaehlt(tmp_path):
    video = tmp_path / "rasen.mp4"
    _schreibe_video(video, mit_linien=False, frames=30)
    punkte, bilanz = kalib.sammle_linienpunkte(video, vision_config(), cv2, np)
    assert punkte == []
    assert bilanz["frames_verworfen"] == bilanz["frames_gelesen"] > 0
    assert bilanz["linien_gepoolt"] == 0
    with pytest.raises(kalib.KalibrierungFehlt):
        kalib.fitte_homographie(punkte, vision_config(), cv2, np)
