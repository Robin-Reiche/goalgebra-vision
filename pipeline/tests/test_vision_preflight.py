"""Preflight-Eignungs-Check (Story 8.1, AC-3 bis AC-5).

Testmaterial ist synthetisch: mit cv2 gezeichnete Frames (gruene Flaeche
mit bzw. ohne Feldlinien). Das echte Referenzvideo ist 2,78 GB gross und
darf keine Test-Fixture werden.
"""

import json

import pytest

cv2 = pytest.importorskip("cv2")
np = pytest.importorskip("numpy")

from squadvector_core import vision  # noqa: E402
from squadvector_core.jobs import (  # noqa: E402
    CANCEL_FILENAME,
    STATE_CANCELLED,
    STATE_FAILED,
    STATE_SUCCEEDED,
    JobsConfig,
    job_dir,
    read_status,
)
from squadvector_pipeline.vision.preflight import (  # noqa: E402
    _homographie_erklaerung,
    _homographie_probe,
    _stichproben_positionen,
    run_preflight,
)

JOBS_CONFIG = JobsConfig(heartbeat_seconds=0.5, orphan_after_seconds=30.0, keep_last=10)

BREITE, HOEHE = 960, 640
RASEN = (60, 130, 60)  # BGR, liegt im HSV-Gruenbereich
WEISS = (245, 245, 245)


def vision_config(**overrides) -> vision.VisionConfig:
    werte = dict(
        formate=("mp4", "mov"),
        max_groesse_gb=8.0,
        max_laenge_minuten=130.0,
        stichproben_frames=6,
        min_feldlinien=6,
        min_frames_mit_feldlinien=4,
        homographie_min_treffer=4,
        homographie_reprojektionsfehler_max_meter=5.0,
        ffprobe_timeout_s=60.0,
        # Story 8.2 haengt drei Sektionen an den Config; der Preflight liest
        # sie nicht, ohne sie liesse sich die Dataclass aber nicht bauen.
        auswahl_gate=vision.AuswahlGateConfig(
            kandidaten=(
                vision.Kandidat(
                    name="a",
                    detector="PekingU/rtdetr_v2_r50vd",
                    detector_klasse="RTDetrV2ForObjectDetection",
                    tracker="bytetrack",
                ),
                vision.Kandidat(
                    name="b",
                    detector="ustc-community/dfine-medium-coco",
                    detector_klasse="DFineForObjectDetection",
                    tracker="ocsort",
                ),
            ),
            detection_precision=0.90,
            detection_recall=0.85,
            track_abdeckung=0.90,
            id_wechsel_pro_spieler_10min=1.5,
            fusspunkt_radius_px=48,
        ),
        qualitaet=vision.QualitaetConfig(
            reprojektionsfehler_max_meter=2.0,
            track_abdeckung_min=0.85,
            pass_praezision_min=0.70,
            schuss_praezision_min=0.60,
            erwartete_personen=22,
        ),
        tracking=vision.TrackingConfig(
            seed=20260720,
            batch_frames=16,
            frame_schritt=1,
            detektion_min_konfidenz=0.50,
            team_stichprobe_detektionen=2000,
            team_max_abstand_lab=30.0,
            rasen_pruef_radius_px=12,
            # Kachelung und Praezision greifen nur im echten _lade_detektor;
            # die Test-Fakes ersetzen ihn komplett, beides ist hier nur
            # Pflichtfeld.
            kachelung=vision.KachelungConfig(spalten=3, zeilen=2, ueberlappung_px=128),
            praezision="fp16",
        ),
        # Story 8.3 haengt drei weitere Sektionen an; der Preflight liest auch
        # sie nicht, ohne sie liesse sich die Dataclass aber nicht bauen.
        # Story 8.12 haengt die Overlay-Fenster an; gelesen werden sie nur vom
        # Overlay-Endpoint der API, ohne sie liesse sich die Dataclass aber
        # nicht bauen. Werte wie in configs/domain.yaml.
        overlay=vision.OverlayConfig(halte_fenster_s=1.0, fenster_s=30.0),
        # Story 8.13 haengt die Auslieferungsgrenze und die gemessene Stauchung
        # an; gelesen werden beide nur von den Lese-Endpoints der API, ohne sie
        # liesse sich die Dataclass aber nicht bauen. Werte wie in
        # configs/domain.yaml.
        auslieferung=vision.AuslieferungConfig(positionen_max_zeilen=50000),
        kalibrierung=vision.KalibrierungConfig(
            stichproben_frames=24,
            min_linien_je_frame=6,
            ransac_toleranz_px=8.0,
            segmente=3,
            segment_ueberlappung_anteil=0.15,
            min_korrespondenzen=8,
            min_korrespondenzen_je_segment=6,
            kompensation_intervall_frames=25,
            kompensation_max_punkte=400,
            drift_toleranz_px=2.0,
            gemessene_stauchung=vision.StauchungConfig(
                laengs=1.531,
                quer=2.879,
                median_m=13.472,
                stichprobe=11880,
                quelle=(
                    "implementation-artifacts/"
                    "befunde-kalibrierung-out-of-sample-2026-07-28.md"
                ),
            ),
        ),
        aggregation=vision.AggregationConfig(
            # Bewusst 5 und nicht die 9 aus configs/domain.yaml: mit 9 traegt
            # die Savitzky-Golay-Glaettung auf einer exakt konstanten Bahn
            # Fliesskomma-Rauschen von rund 1e-15 ein, und ein Test, der genau
            # AUF der Sprint-Schwelle von 5,5 m/s prueft, zerfaellt dann in
            # zwei Episoden. Den echten Produktionsstand prueft
            # core/tests/test_vision.py gegen die Repo-Config, die
            # Kennzahlen-Tests setzen ihr Fenster ohnehin je Fall selbst.
            glaettung_fenster_frames=5,
            glaettung_ordnung=2,
            max_geschwindigkeit_m_s=12.0,
            max_beschleunigung_m_s2=8.0,
            sprint_min_geschwindigkeit_m_s=5.5,
            sprint_min_dauer_s=1.0,
            ballbesitz_max_abstand_m=3.0,
            pass_min_distanz_m=5.0,
            pass_max_dauer_s=4.0,
            schuss_min_geschwindigkeit_m_s=12.0,
            schuss_max_dauer_s=2.5,
            tor_halbbreite_m=3.66,
            heuristik_toleranz_s=2.0,
        ),
        # null = noch nicht gemessen (AR-11), Stand vor dem 8.3B-Gate.
        heuristik_guete=vision.HeuristikGueteConfig(
            pass_praezision=None,
            pass_recall=None,
            pass_stichprobe=None,
            schuss_praezision=None,
            schuss_recall=None,
            schuss_stichprobe=None,
            ball_praezision=None,
            ball_recall=None,
            ball_stichprobe=None,
            quelle=None,
        ),
        # Story 8.8 haengt die Nachtrainings-Parameter an; gelesen werden sie
        # nur von nachtraining.py, ohne sie liesse sich die Dataclass aber
        # nicht bauen. Werte wie in configs/domain.yaml.
        nachtraining=vision.NachtrainingConfig(
            label_min_konfidenz=0.80,
            label_frame_schritt=25,
            blob_min_flaeche_px=400,
            blob_max_flaeche_px=8000,
            blob_min_hoehe_breite=1.0,
            blob_max_hoehe_breite=4.0,
            blob_max_iou_mit_detektion=0.10,
            augment_zoom_min=0.5,
            augment_zoom_max=2.0,
            augment_spiegeln_anteil=0.5,
            epochen=2,
            batch_kacheln=4,
            lernrate=0.0001,
            gewichtsverfall=0.0001,
            validierungs_anteil=0.2,
            gate_precision_min=0.85,
            gate_recall_min=0.80,
        ),
        # Story 8.10 haengt die Sonden-Schwellen an; gelesen werden sie nur von
        # ball_sonde.py, ohne sie liesse sich die Dataclass aber nicht bauen.
        # Werte wie in configs/domain.yaml.
        ball_sonde=vision.BallSondeConfig(
            abtast_fps=5.0,
            hintergrund_historie_frames=250,
            hintergrund_varianz_schwelle=16.0,
            min_flaeche_px=4,
            max_flaeche_px=300,
            max_seitenverhaeltnis=4.0,
            treffer_radius_px=24,
        ),
        # Story 8.14 haengt die Werte der Formatspannen-Sonde an; gelesen
        # werden sie nur von formatspanne.py, ohne sie liesse sich die
        # Dataclass aber nicht bauen. Werte wie in configs/domain.yaml.
        formatspanne=vision.FormatspanneConfig(
            start_s=600.0,
            klipp_s=30.0,
            kurz_abschnitt_s=0.5,
            klippe_je_format=7,
        ),
    )
    werte.update(overrides)
    return vision.VisionConfig(**werte)


def _feld_frame(mit_linien: bool):
    """Ein Frame: Rasen, optional ein frontal gezeichnetes Spielfeld."""
    frame = np.full((HOEHE, BREITE, 3), RASEN, dtype=np.uint8)
    if not mit_linien:
        return frame
    rand_x, rand_y = 60, 40
    x0, y0 = rand_x, rand_y
    x1, y1 = BREITE - rand_x, HOEHE - rand_y
    laenge, breite = x1 - x0, y1 - y0

    def px(meter_x: float, meter_y: float):
        # Pitch (105 x 68, Ursprung unten links) -> Bild (y gespiegelt)
        return (
            int(round(x0 + meter_x / vision.PITCH_LAENGE_M * laenge)),
            int(round(y1 - meter_y / vision.PITCH_BREITE_M * breite)),
        )

    cv2.rectangle(frame, (x0, y0), (x1, y1), WEISS, 2)
    cv2.line(frame, px(52.5, 0), px(52.5, 68), WEISS, 2)
    for nah, fern in ((0.0, 16.5), (105.0, 88.5)):  # Strafraeume
        cv2.line(frame, px(nah, 13.84), px(fern, 13.84), WEISS, 2)
        cv2.line(frame, px(fern, 13.84), px(fern, 54.16), WEISS, 2)
        cv2.line(frame, px(fern, 54.16), px(nah, 54.16), WEISS, 2)
    for nah, fern in ((0.0, 5.5), (105.0, 99.5)):  # Torraeume
        cv2.line(frame, px(nah, 24.84), px(fern, 24.84), WEISS, 2)
        cv2.line(frame, px(fern, 24.84), px(fern, 43.16), WEISS, 2)
        cv2.line(frame, px(fern, 43.16), px(nah, 43.16), WEISS, 2)
    return frame


def _schreibe_video(pfad, mit_linien: bool, frames: int = 30):
    writer = cv2.VideoWriter(str(pfad), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (BREITE, HOEHE))
    if not writer.isOpened():
        pytest.skip("Kein mp4v-Encoder verfuegbar")
    try:
        frame = _feld_frame(mit_linien)
        for _ in range(frames):
            writer.write(frame)
    finally:
        writer.release()


def _lege_analyse_an(data_dir, mit_linien=True, video=True, frames=30):
    analyse_id = vision.new_analyse_id()
    verzeichnis = vision.analyse_dir(data_dir, analyse_id)
    for name in vision.SUBDIRS:
        (verzeichnis / name).mkdir(parents=True, exist_ok=True)
    if video:
        _schreibe_video(verzeichnis / vision.INPUT_DIRNAME / "original.mp4", mit_linien, frames)
    return analyse_id


def _befund(data_dir, analyse_id) -> dict:
    return json.loads(vision.befund_path(data_dir, analyse_id).read_text(encoding="utf-8"))


def _job_status(data_dir, job_id):
    return read_status(job_dir(data_dir, job_id))


def test_feldvideo_ist_geeignet(tmp_path):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, mit_linien=True)
    job_id = "20260719T221530Z_a1b2c3"
    assert run_preflight(data_dir, JOBS_CONFIG, vision_config(), job_id=job_id, analyse_id=analyse_id) == 0
    assert _job_status(data_dir, job_id).state == STATE_SUCCEEDED
    befund = _befund(data_dir, analyse_id)
    assert befund["geeignet"] is True
    namen = {k["name"] for k in befund["kriterien"]}
    assert namen == {"feldlinien", "homographie"}
    for kriterium in befund["kriterien"]:
        assert kriterium["erfuellt"] is True
        assert kriterium["gemessen"] is not None
        assert kriterium["schwelle"] is not None
        assert kriterium["erklaerung"].strip()


def test_rasen_ohne_linien_ist_ungeeignet(tmp_path):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, mit_linien=False)
    job_id = "20260719T221531Z_a1b2c3"
    # Der Job selbst gelingt: er hat gemessen. Nur das Ergebnis ist negativ.
    assert run_preflight(data_dir, JOBS_CONFIG, vision_config(), job_id=job_id, analyse_id=analyse_id) == 0
    assert _job_status(data_dir, job_id).state == STATE_SUCCEEDED
    befund = _befund(data_dir, analyse_id)
    assert befund["geeignet"] is False
    linien = next(k for k in befund["kriterien"] if k["name"] == "feldlinien")
    assert linien["erfuellt"] is False
    assert linien["gemessen"] == 0
    assert linien["schwelle"] == 4
    assert "Feldkalibrierung" in linien["erklaerung"]


def test_vier_schnittpunkte_erfuellen_die_homographie_nicht():
    """Die vier aeussersten Punkte sind die Anker: sie bilden per Konstruktion
    exakt auf die Feldecken ab. Zaehlten sie mit, waere jedes Rechteck aus vier
    Punkten automatisch bestanden und das Kriterium koennte nie reissen."""
    rechteck = [(0.0, 0.0), (900.0, 0.0), (900.0, 600.0), (0.0, 600.0)]
    treffer, fehler, kandidaten = _homographie_probe(rechteck, vision_config(), cv2, np)
    # kandidaten None: nach dem Ankerausschluss blieb kein Punkt zum Messen
    # uebrig, null heisst unbekannt, nie 0 (AR-11).
    assert (treffer, fehler, kandidaten) == (0, None, None)


def test_stichproben_positionen_sind_duplikatfrei():
    """Bei kurzen Videos fallen mehrere Positionen auf denselben Frame. Ohne
    Deduplizierung zaehlte ein einziger Frame mehrfach in
    min_frames_mit_feldlinien."""
    positionen = _stichproben_positionen(6, 12)
    assert positionen == sorted(set(positionen))
    assert len(positionen) < 12


def test_zu_kurzes_video_faellt_durch_statt_die_schwelle_zu_senken(tmp_path):
    """Ein Video mit zu wenigen verschiedenen Stichproben-Frames ist nicht
    bewertbar. Die Schwelle bleibt stehen, sonst traegt ein einziger
    linienreicher Frame das ganze Kriterium."""
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, mit_linien=True, frames=3)
    job_id = "20260719T221536Z_a1b2c3"
    assert (
        run_preflight(data_dir, JOBS_CONFIG, vision_config(), job_id=job_id, analyse_id=analyse_id)
        == 0
    )
    befund = _befund(data_dir, analyse_id)
    linien = next(k for k in befund["kriterien"] if k["name"] == "feldlinien")
    assert linien["schwelle"] == 4
    assert linien["erfuellt"] is False
    assert befund["geeignet"] is False
    assert "verschiedene Stichproben-Frames" in linien["erklaerung"]


def test_nicht_bewertbare_homographie_meldet_gemessen_null():
    """AR-11: wo gar nichts gemessen wurde, ist der Wert null, nie 0."""
    treffer, fehler, kandidaten = _homographie_probe(
        [(0.0, 0.0), (900.0, 0.0), (450.0, 600.0)], vision_config(), cv2, np
    )
    assert (treffer, fehler, kandidaten) == (0, None, None)
    assert "nicht bewertbar" in _homographie_erklaerung(0, None, None, vision_config())


def test_erklaerungstexte_nutzen_deutsches_dezimalkomma():
    text = _homographie_erklaerung(0, None, 7, vision_config())
    assert "5,0 m" in text
    assert "5.0" not in text


def test_unlesbare_datei_endet_als_failed_mit_deutschem_grund(tmp_path):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, video=False)
    (vision.analyse_dir(data_dir, analyse_id) / vision.INPUT_DIRNAME / "original.mp4").write_bytes(
        b"kein video"
    )
    job_id = "20260719T221532Z_a1b2c3"
    assert run_preflight(data_dir, JOBS_CONFIG, vision_config(), job_id=job_id, analyse_id=analyse_id) == 1
    status = _job_status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "Video" in (status.message or "")


def test_fehlende_datei_endet_als_failed(tmp_path):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, video=False)
    job_id = "20260719T221533Z_a1b2c3"
    assert run_preflight(data_dir, JOBS_CONFIG, vision_config(), job_id=job_id, analyse_id=analyse_id) == 1
    status = _job_status(data_dir, job_id)
    assert status.state == STATE_FAILED
    assert "Videodatei" in (status.message or "")


def test_cancel_datei_beendet_den_lauf_als_cancelled(tmp_path):
    data_dir = tmp_path / "data"
    analyse_id = _lege_analyse_an(data_dir, mit_linien=True)
    job_id = "20260719T221534Z_a1b2c3"
    verzeichnis = job_dir(data_dir, job_id)
    verzeichnis.mkdir(parents=True, exist_ok=True)
    (verzeichnis / CANCEL_FILENAME).touch()
    assert run_preflight(data_dir, JOBS_CONFIG, vision_config(), job_id=job_id, analyse_id=analyse_id) == 1
    assert _job_status(data_dir, job_id).state == STATE_CANCELLED
    assert not vision.befund_path(data_dir, analyse_id).exists()


def test_ungueltige_analyse_id_ist_aufruf_fehler(tmp_path):
    data_dir = tmp_path / "data"
    assert (
        run_preflight(
            data_dir,
            JOBS_CONFIG,
            vision_config(),
            job_id="20260719T221535Z_a1b2c3",
            analyse_id="../boese",
        )
        == 2
    )
