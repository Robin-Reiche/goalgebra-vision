"""Kamerabewegungs-Kompensation (Story 8.3A).

Testmaterial ist synthetisch: dasselbe Feld wie im Preflight, ab einem
bekannten Frame um einen bekannten Versatz verschoben. Damit ist die
gemessene Drift gegen einen exakt bekannten Sollwert pruefbar.
"""

import dataclasses

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from squadvector_pipeline.vision import kalibrierung as kalib  # noqa: E402
from squadvector_pipeline.vision import kamerabewegung as kb  # noqa: E402
from squadvector_pipeline.vision.preflight import (  # noqa: E402
    _fasse_kollineare_zusammen,
    _linien_segmente,
    _schnittpunkte,
)

from test_vision_kalibrierung import _px  # noqa: E402
from test_vision_preflight import (  # noqa: E402
    BREITE,
    HOEHE,
    RASEN,
    _feld_frame,
    vision_config,
)

INTERVALL = 5


def _config(*, intervall: int = INTERVALL, toleranz: float = 2.0):
    basis = vision_config()
    return vision_config(
        kalibrierung=dataclasses.replace(
            basis.kalibrierung,
            kompensation_intervall_frames=intervall,
            drift_toleranz_px=toleranz,
        )
    )


def _verschoben(frame, dx: float, dy: float):
    matrix = np.asarray([[1.0, 0.0, dx], [0.0, 1.0, dy]], dtype="float64")
    return cv2.warpAffine(
        frame,
        matrix,
        (BREITE, HOEHE),
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=RASEN,
    )


def _schreibe_drift_video(pfad, dx: float, dy: float, frames: int = 30, ab: int = 1):
    """Frames vor ``ab`` unverschoben, danach um (dx, dy) versetzt."""
    writer = cv2.VideoWriter(str(pfad), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (BREITE, HOEHE))
    if not writer.isOpened():
        pytest.skip("Kein mp4v-Encoder verfuegbar")
    try:
        ruhig = _feld_frame(True)
        bewegt = _verschoben(ruhig, dx, dy)
        for nummer in range(frames):
            writer.write(ruhig if nummer < ab else bewegt)
    finally:
        writer.release()


def _bewegte_keyframes(tabelle):
    """Keyframes ab dem ersten verschobenen Frame (Keyframe 0 ist die Referenz)."""
    return [zeile for zeile in tabelle if zeile["frame"] > 0]


def test_bekannter_versatz_wird_unter_einem_pixel_genau_geschaetzt(tmp_path):
    video = tmp_path / "drift.mp4"
    _schreibe_drift_video(video, dx=6.0, dy=-4.0)
    tabelle = kb.schaetze_drift(video, 0, _config(), cv2, np)
    assert [zeile["frame"] for zeile in tabelle] == [0, 5, 10, 15, 20, 25]
    # dx/dy sind der RUECK-Versatz: ein um +6 px verschobener Keyframe liefert -6.
    for zeile in _bewegte_keyframes(tabelle):
        assert abs(zeile["dx"] - (-6.0)) < 1.0
        assert abs(zeile["dy"] - 4.0) < 1.0
    # Der Referenz-Keyframe misst sich gegen sich selbst: Identitaet.
    assert abs(tabelle[0]["dx"]) < 1.0 and abs(tabelle[0]["dy"]) < 1.0
    assert tabelle[0]["stabil"] is True


def test_stabil_kippt_an_der_drift_toleranz(tmp_path):
    video = tmp_path / "drift.mp4"
    _schreibe_drift_video(video, dx=3.0, dy=0.0)
    eng = kb.schaetze_drift(video, 0, _config(toleranz=2.0), cv2, np)
    weit = kb.schaetze_drift(video, 0, _config(toleranz=4.0), cv2, np)
    assert all(zeile["stabil"] is False for zeile in _bewegte_keyframes(eng))
    assert all(zeile["stabil"] is True for zeile in _bewegte_keyframes(weit))


def test_keyframe_ohne_fitbare_transformation_ist_durchgehend_null(tmp_path):
    """Zu wenige verfolgbare Punkte: die Zeile ist null, nicht Identitaet."""
    frame = _feld_frame(True)
    grau = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    punkte = cv2.goodFeaturesToTrack(grau, maxCorners=400, qualityLevel=0.01, minDistance=10)
    zeile = kb._keyframe(7, frame, grau, punkte[:2], _config(), cv2, np)
    assert zeile["frame"] == 7
    assert zeile["stabil"] is None
    assert all(zeile[name] is None for name in kb.MATRIX_FELDER)
    assert zeile["dx"] is None and zeile["dy"] is None


def test_interpolation_ueberbrueckt_null_keyframes():
    """Eine null-Zeile heisst 'nicht gemessen', nicht 'keine Drift'."""
    tabelle = [
        {"frame": 0, "m00": 1.0, "m01": 0.0, "m02": 0.0, "m10": 0.0, "m11": 1.0, "m12": 0.0},
        kb._leere_zeile(10),
        {"frame": 20, "m00": 1.0, "m01": 0.0, "m02": -10.0, "m10": 0.0, "m11": 1.0, "m12": 0.0},
    ]
    mitte = kb.kompensiere([[100.0, 100.0]], 10, tabelle, np)
    assert mitte[0] == pytest.approx([95.0, 100.0])
    # Ausserhalb der Stuetzstellen wird der Randwert gehalten, nicht extrapoliert.
    assert kb.kompensiere([[100.0, 100.0]], 999, tabelle, np)[0] == pytest.approx(
        [90.0, 100.0]
    )
    assert kb.kompensiere([[100.0, 100.0]], -5, tabelle, np)[0] == pytest.approx(
        [100.0, 100.0]
    )


def test_ohne_stuetzstellen_bleibt_die_kompensation_identitaet():
    punkte = [[10.0, 20.0], [30.0, 40.0]]
    for tabelle in ([], [kb._leere_zeile(0)], None):
        assert kb.kompensiere(punkte, 3, tabelle, np).tolist() == punkte


def test_kompensation_und_homographie_ergeben_die_unverschobene_position(tmp_path):
    video = tmp_path / "drift.mp4"
    versatz_x, versatz_y = 6.0, -4.0
    _schreibe_drift_video(video, dx=versatz_x, dy=versatz_y)
    config = _config()
    tabelle = kb.schaetze_drift(video, 0, config, cv2, np)

    punkte = _schnittpunkte(
        _fasse_kollineare_zusammen(_linien_segmente(_feld_frame(True), cv2, np)),
        BREITE,
        HOEHE,
    )
    matrix, korrespondenzen = kalib.fitte_homographie(punkte, config, cv2, np)
    kalibrierung = kalib.fitte_segmente(korrespondenzen, matrix, config, cv2, np)

    soll = (30.0, 20.0)
    ruhig_px = _px(*soll)
    bewegt_px = [[ruhig_px[0] + versatz_x, ruhig_px[1] + versatz_y]]
    ohne = kalib.projiziere(bewegt_px, kalibrierung, np)[0]
    mit = kalib.projiziere(
        kb.kompensiere(bewegt_px, 20, tabelle, np), kalibrierung, np
    )[0]
    assert np.hypot(mit[0] - soll[0], mit[1] - soll[1]) < 0.5
    # Ohne Kompensation bleibt der Versatz stehen: die Messung wirkt.
    assert np.hypot(ohne[0] - soll[0], ohne[1] - soll[1]) > np.hypot(
        mit[0] - soll[0], mit[1] - soll[1]
    )
