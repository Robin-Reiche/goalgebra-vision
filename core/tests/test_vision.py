"""Tests fuer den Vision-Kontrakt (Story 8.1): Config-Loader gegen die
vision-Sektion aus configs/domain.yaml, Analyse-IDs und der Pfad-Guard
von analyse_dir (das ID-Muster ist zugleich der Traversal-Schutz)."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from squadvector_core import vision

_GUT = """
vision:
  auswahl_gate:
    kandidaten:
      - name: a
        detector: PekingU/rtdetr_v2_r50vd
        detector_klasse: RTDetrV2ForObjectDetection
        tracker: bytetrack
      - name: b
        detector: ustc-community/dfine-medium-coco
        detector_klasse: DFineForObjectDetection
        tracker: ocsort
    muss_schwellen:
      detection_precision: 0.60
      detection_recall: 0.55
    berichtete_kennzahlen:
      track_abdeckung: 0.90
      id_wechsel_pro_spieler_10min: 1.5
    gewaehlt: b
    fusspunkt_radius_px: 48
  tracking:
    seed: 20260720
    batch_frames: 16
    frame_schritt: 1
    detektion_min_konfidenz: 0.50
    team_stichprobe_detektionen: 2000
    team_max_abstand_lab: 30.0
    rasen_pruef_radius_px: 12
    praezision: fp16
    kachelung:
      spalten: 3
      zeilen: 2
      ueberlappung_px: 128
  qualitaet:
    reprojektionsfehler_max_meter: 2.0
    track_abdeckung_min: 0.85
    pass_praezision_min: 0.70
    schuss_praezision_min: 0.60
    erwartete_personen: 22
  overlay:
    halte_fenster_s: 1.0
    fenster_s: 30.0
  auslieferung:
    positionen_max_zeilen: 50000
  kalibrierung:
    stichproben_frames: 24
    min_linien_je_frame: 6
    ransac_toleranz_px: 8.0
    segmente: 3
    segment_ueberlappung_anteil: 0.15
    min_korrespondenzen: 8
    min_korrespondenzen_je_segment: 6
    kompensation_intervall_frames: 25
    kompensation_max_punkte: 400
    drift_toleranz_px: 2.0
    gemessene_stauchung:
      laengs: 1.531
      quer: 2.879
      median_m: 13.472
      stichprobe: 11880
      quelle: implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md
  aggregation:
    glaettung_fenster_frames: 9
    glaettung_ordnung: 2
    max_geschwindigkeit_m_s: 12.0
    max_beschleunigung_m_s2: 8.0
    sprint_min_geschwindigkeit_m_s: 5.5
    sprint_min_dauer_s: 1.0
    ballbesitz_max_abstand_m: 3.0
    pass_min_distanz_m: 5.0
    pass_max_dauer_s: 4.0
    schuss_min_geschwindigkeit_m_s: 12.0
    schuss_max_dauer_s: 2.5
    tor_halbbreite_m: 3.66
    heuristik_toleranz_s: 2.0
  heuristik_guete:
    pass_praezision: null
    pass_recall: null
    pass_stichprobe: null
    schuss_praezision: null
    schuss_recall: null
    schuss_stichprobe: null
    ball_praezision: null
    ball_recall: null
    ball_stichprobe: null
    quelle: null
  nachtraining:
    label_min_konfidenz: 0.80
    label_frame_schritt: 25
    blob_min_flaeche_px: 400
    blob_max_flaeche_px: 8000
    blob_min_hoehe_breite: 1.0
    blob_max_hoehe_breite: 4.0
    blob_max_iou_mit_detektion: 0.10
    augment_zoom_min: 0.5
    augment_zoom_max: 2.0
    augment_spiegeln_anteil: 0.5
    epochen: 2
    batch_kacheln: 4
    lernrate: 0.0001
    gewichtsverfall: 0.0001
    validierungs_anteil: 0.2
    gate_precision_min: 0.85
    gate_recall_min: 0.80
  ball_sonde:
    abtast_fps: 5.0
    hintergrund_historie_frames: 250
    hintergrund_varianz_schwelle: 16.0
    min_flaeche_px: 4
    max_flaeche_px: 300
    max_seitenverhaeltnis: 4.0
    treffer_radius_px: 24
  formatspanne:
    start_s: 600.0
    klipp_s: 30.0
    kurz_abschnitt_s: 0.5
    klippe_je_format: 7
  upload:
    formate: [mp4, mov]
    max_groesse_gb: 8
    max_laenge_minuten: 130
  preflight:
    stichproben_frames: 12
    min_feldlinien: 6
    min_frames_mit_feldlinien: 8
    homographie_min_treffer: 4
    homographie_reprojektionsfehler_max_meter: 5.0
    ffprobe_timeout_s: 60
"""


def _write_domain(tmp_path, monkeypatch, content: str) -> None:
    cfg = tmp_path / "configs"
    cfg.mkdir(exist_ok=True)
    (cfg / "domain.yaml").write_text(content, encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))


def test_load_vision_config_reads_section(tmp_path, monkeypatch):
    _write_domain(tmp_path, monkeypatch, _GUT)
    config = vision.load_vision_config()
    assert config.formate == ("mp4", "mov")
    assert config.max_groesse_bytes == 8_000_000_000
    assert config.max_laenge_minuten == 130.0
    assert config.stichproben_frames == 12
    assert config.min_frames_mit_feldlinien == 8
    assert config.ffprobe_timeout_s == 60.0


def test_load_vision_config_requires_section(tmp_path, monkeypatch):
    """Anders als bei jobs gibt es keine stillen Defaults: fehlende Sektion
    ist ein harter Konfigurationsfehler mit deutscher Meldung."""
    _write_domain(tmp_path, monkeypatch, "coverage:\n  voll: 0.9\n")
    with pytest.raises(vision.VisionConfigError, match="vision"):
        vision.load_vision_config()


def test_load_vision_config_rejects_missing_key(tmp_path, monkeypatch):
    _write_domain(tmp_path, monkeypatch, _GUT.replace("    min_feldlinien: 6\n", ""))
    with pytest.raises(vision.VisionConfigError, match="min_feldlinien"):
        vision.load_vision_config()


def test_load_vision_config_rejects_zero_size(tmp_path, monkeypatch):
    _write_domain(tmp_path, monkeypatch, _GUT.replace("max_groesse_gb: 8", "max_groesse_gb: 0"))
    with pytest.raises(vision.VisionConfigError, match="max_groesse_gb"):
        vision.load_vision_config()


def test_load_vision_config_rejects_empty_formats(tmp_path, monkeypatch):
    _write_domain(tmp_path, monkeypatch, _GUT.replace("formate: [mp4, mov]", "formate: []"))
    with pytest.raises(vision.VisionConfigError, match="formate"):
        vision.load_vision_config()


def test_load_vision_config_rejects_more_required_frames_than_samples(tmp_path, monkeypatch):
    _write_domain(
        tmp_path, monkeypatch, _GUT.replace("min_frames_mit_feldlinien: 8", "min_frames_mit_feldlinien: 20")
    )
    with pytest.raises(vision.VisionConfigError, match="min_frames_mit_feldlinien"):
        vision.load_vision_config()


def test_load_vision_config_reads_gate_tracking_and_qualitaet(tmp_path, monkeypatch):
    """Story 8.2: die drei Sektionen haengen als eigene Dataclasses am Config."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    config = vision.load_vision_config()
    assert [k.name for k in config.auswahl_gate.kandidaten] == ["a", "b"]
    assert config.auswahl_gate.kandidat("b").detector_klasse == "DFineForObjectDetection"
    # Neuverankerung Correct-Course 2026-07-22: Muss ist der Worst-Case-Boden,
    # Abdeckung/ID-Wechsel kommen aus berichtete_kennzahlen, gewaehlt ist gesetzt.
    assert config.auswahl_gate.detection_precision == 0.60
    assert config.auswahl_gate.detection_recall == 0.55
    assert config.auswahl_gate.track_abdeckung == 0.90
    assert config.auswahl_gate.id_wechsel_pro_spieler_10min == 1.5
    assert config.auswahl_gate.gewaehlt == "b"
    assert config.tracking.seed == 20260720
    assert config.tracking.batch_frames == 16
    assert config.tracking.team_max_abstand_lab == 30.0
    assert config.qualitaet.track_abdeckung_min == 0.85
    assert config.qualitaet.erwartete_personen == 22


def test_auswahl_gate_rejects_unknown_kandidat(tmp_path, monkeypatch):
    _write_domain(tmp_path, monkeypatch, _GUT)
    gate = vision.load_vision_config().auswahl_gate
    with pytest.raises(vision.VisionConfigError, match="Unbekannter Kandidat"):
        gate.kandidat("c")


def _geaendertes_domain(tmp_path, monkeypatch, aendere) -> None:
    """Schreibt _GUT mit einer Aenderung an der geparsten Struktur."""
    import yaml

    data = yaml.safe_load(_GUT)
    aendere(data["vision"])
    _write_domain(tmp_path, monkeypatch, yaml.safe_dump(data))


@pytest.mark.parametrize(
    "sektion",
    ["auswahl_gate", "tracking", "qualitaet", "kalibrierung", "aggregation", "heuristik_guete"],
)
def test_load_vision_config_requires_new_sections(tmp_path, monkeypatch, sektion):
    """Fehlende Sektion ist ein harter Fehler mit deutscher Meldung, kein Default."""
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v.pop(sektion))
    with pytest.raises(vision.VisionConfigError, match=sektion):
        vision.load_vision_config()


def test_load_vision_config_rejects_single_kandidat(tmp_path, monkeypatch):
    """Das Gate vergleicht Kombinationen: mit einem Kandidaten gibt es nichts zu vergleichen."""
    def kuerze(v):
        v["auswahl_gate"]["kandidaten"] = v["auswahl_gate"]["kandidaten"][:1]

    _geaendertes_domain(tmp_path, monkeypatch, kuerze)
    with pytest.raises(vision.VisionConfigError, match="mindestens zwei"):
        vision.load_vision_config()


def test_load_vision_config_rejects_duplicate_kandidat_names(tmp_path, monkeypatch):
    def dopple(v):
        v["auswahl_gate"]["kandidaten"][1]["name"] = "a"

    _geaendertes_domain(tmp_path, monkeypatch, dopple)
    with pytest.raises(vision.VisionConfigError, match="doppelte"):
        vision.load_vision_config()


def test_load_vision_config_rejects_missing_tracking_key(tmp_path, monkeypatch):
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v["tracking"].pop("batch_frames"))
    with pytest.raises(vision.VisionConfigError, match="batch_frames"):
        vision.load_vision_config()


def test_repo_domain_yaml_carries_vision_tracking():
    """Die versionierte configs/domain.yaml traegt die Tracking-Parameter (Spec 8.2)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    assert set(data["vision"]["tracking"]) == {
        "seed",
        "batch_frames",
        "frame_schritt",
        "detektion_min_konfidenz",
        "team_stichprobe_detektionen",
        "team_max_abstand_lab",
        "rasen_pruef_radius_px",
        "praezision",
        "kachelung",
    }
    assert set(data["vision"]["tracking"]["kachelung"]) == {
        "spalten",
        "zeilen",
        "ueberlappung_px",
    }
    # Neuverankerung Correct-Course 2026-07-22: Muss = Worst-Case-Detektions-
    # Boden, Abdeckung/ID-Wechsel als berichtete (nicht blockierende) Kennzahlen,
    # gewaehlt: b.
    gate = data["vision"]["auswahl_gate"]
    assert gate["muss_schwellen"] == {
        "detection_precision": 0.60,
        "detection_recall": 0.55,
    }
    # Neuverankerung Correct-Course 2026-07-26: 0.90 und 1.5 stammten aus keinem
    # belegten Vergleichspunkt. Die neuen Werte sind aus Literatur und Recall-
    # Deckel hergeleitete Zielmarken, nicht gemessene Ist-Werte: gemessen sind
    # 0.076 bis 0.18 Abdeckung und 273.6 ID-Wechsel je Spieler und 10 Minuten.
    assert gate["berichtete_kennzahlen"] == {
        "track_abdeckung": 0.60,
        "id_wechsel_pro_spieler_10min": 30.0,
    }
    assert gate["gewaehlt"] == "b"


def test_repo_domain_yaml_carries_vision_preflight():
    """Die versionierte configs/domain.yaml traegt die Schwellen (Spec 8.1)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    assert set(data["vision"]["preflight"]) == {
        "stichproben_frames",
        "min_feldlinien",
        "min_frames_mit_feldlinien",
        "homographie_min_treffer",
        "homographie_reprojektionsfehler_max_meter",
        "ffprobe_timeout_s",
    }


def test_repo_domain_yaml_loads_with_real_config():
    """Der Loader liest die echte Repo-Config ohne Nacharbeit."""
    config = vision.load_vision_config()
    assert config.formate
    assert config.max_groesse_bytes > 0


def test_new_analyse_id_matches_pattern_and_sorts():
    early = vision.new_analyse_id(datetime(2026, 7, 19, 8, 0, 0, tzinfo=timezone.utc))
    late = vision.new_analyse_id(datetime(2026, 7, 19, 9, 0, 0, tzinfo=timezone.utc))
    assert vision.ANALYSE_ID_PATTERN.match(early)
    assert vision.ANALYSE_ID_PATTERN.match(late)
    assert early < late


@pytest.mark.parametrize(
    "boese",
    ["../evil", "..", "/etc/passwd", "20260719T080000Z_../foo", "", "20260719T080000Z_XYZ12"],
)
def test_analyse_dir_rejects_traversal(tmp_path, boese):
    with pytest.raises(vision.VisionConfigError):
        vision.analyse_dir(tmp_path, boese)


def test_analyse_dir_builds_layout_path(tmp_path):
    analyse_id = vision.new_analyse_id()
    pfad = vision.analyse_dir(tmp_path, analyse_id)
    assert pfad == tmp_path / vision.CV_DIRNAME / analyse_id
    assert vision.SUBDIRS[0] == vision.INPUT_DIRNAME


def test_input_video_path_findet_die_hochgeladene_datei(tmp_path):
    analyse_id = vision.new_analyse_id()
    eingang = vision.analyse_dir(tmp_path, analyse_id) / vision.INPUT_DIRNAME
    eingang.mkdir(parents=True)
    ziel = eingang / f"{vision.INPUT_STEM}.mp4"
    ziel.write_bytes(b"\x00\x01")
    assert vision.input_video_path(tmp_path, analyse_id) == ziel


def test_input_video_path_ist_none_bei_leerem_eingang(tmp_path):
    """Zeile ohne Datei ist ein realer Zustand (abgebrochenes Aufraeumen)."""
    analyse_id = vision.new_analyse_id()
    (vision.analyse_dir(tmp_path, analyse_id) / vision.INPUT_DIRNAME).mkdir(parents=True)
    assert vision.input_video_path(tmp_path, analyse_id) is None


def test_input_video_path_ist_none_ohne_verzeichnis(tmp_path):
    assert vision.input_video_path(tmp_path, vision.new_analyse_id()) is None


def test_input_video_path_weist_unbrauchbare_id_ab(tmp_path):
    with pytest.raises(vision.VisionConfigError):
        vision.input_video_path(tmp_path, "../../etc")


def test_load_vision_config_reads_kachelung_und_fusspunkt_radius(tmp_path, monkeypatch):
    """Mess-Neuverankerung 2026-07-21 (T-9.5): neue Pflicht-Parameter."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    config = vision.load_vision_config()
    assert config.auswahl_gate.fusspunkt_radius_px == 48
    assert config.tracking.kachelung.spalten == 3
    assert config.tracking.kachelung.zeilen == 2
    assert config.tracking.kachelung.ueberlappung_px == 128


def test_load_vision_config_rejects_missing_kachelung(tmp_path, monkeypatch):
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v["tracking"].pop("kachelung"))
    with pytest.raises(vision.VisionConfigError, match="kachelung"):
        vision.load_vision_config()


_KALIBRIERUNG_SCHLUESSEL = (
    "stichproben_frames",
    "min_linien_je_frame",
    "ransac_toleranz_px",
    "segmente",
    "segment_ueberlappung_anteil",
    "min_korrespondenzen",
    "min_korrespondenzen_je_segment",
    "kompensation_intervall_frames",
    "kompensation_max_punkte",
    "drift_toleranz_px",
    # Story 8.13: Unterabschnitt statt Einzelwert, deshalb steht er hier als
    # Schluessel der Sektion. Seine eigenen Schluessel prueft
    # _STAUCHUNG_SCHLUESSEL weiter unten.
    "gemessene_stauchung",
)
_AGGREGATION_SCHLUESSEL = (
    "glaettung_fenster_frames",
    "glaettung_ordnung",
    "max_geschwindigkeit_m_s",
    "max_beschleunigung_m_s2",
    "sprint_min_geschwindigkeit_m_s",
    "sprint_min_dauer_s",
    "ballbesitz_max_abstand_m",
    "pass_min_distanz_m",
    "pass_max_dauer_s",
    "schuss_min_geschwindigkeit_m_s",
    "schuss_max_dauer_s",
    "tor_halbbreite_m",
    "heuristik_toleranz_s",
)
_HEURISTIK_GUETE_SCHLUESSEL = (
    "pass_praezision",
    "pass_recall",
    "pass_stichprobe",
    "schuss_praezision",
    "schuss_recall",
    "schuss_stichprobe",
    "ball_praezision",
    "ball_recall",
    "ball_stichprobe",
    "quelle",
)
_NACHTRAINING_SCHLUESSEL = (
    "label_min_konfidenz",
    "label_frame_schritt",
    "blob_min_flaeche_px",
    "blob_max_flaeche_px",
    "blob_min_hoehe_breite",
    "blob_max_hoehe_breite",
    "blob_max_iou_mit_detektion",
    "augment_zoom_min",
    "augment_zoom_max",
    "augment_spiegeln_anteil",
    "epochen",
    "batch_kacheln",
    "lernrate",
    "gewichtsverfall",
    "validierungs_anteil",
    "gate_precision_min",
    "gate_recall_min",
)
_BALL_SONDE_SCHLUESSEL = (
    "abtast_fps",
    "hintergrund_historie_frames",
    "hintergrund_varianz_schwelle",
    "min_flaeche_px",
    "max_flaeche_px",
    "max_seitenverhaeltnis",
    "treffer_radius_px",
)
_FORMATSPANNE_SCHLUESSEL = (
    "start_s",
    "klipp_s",
    "kurz_abschnitt_s",
    "klippe_je_format",
)
_QUALITAET_SCHLUESSEL = (
    "reprojektionsfehler_max_meter",
    "track_abdeckung_min",
    "pass_praezision_min",
    "schuss_praezision_min",
    "erwartete_personen",
)


def test_load_vision_config_reads_kalibrierung_aggregation_und_guete(tmp_path, monkeypatch):
    """Story 8.3: die drei neuen Sektionen haengen als eigene Dataclasses am Config."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    config = vision.load_vision_config()
    assert config.kalibrierung.stichproben_frames == 24
    assert config.kalibrierung.segmente == 3
    assert config.kalibrierung.segment_ueberlappung_anteil == 0.15
    assert config.kalibrierung.min_korrespondenzen == 8
    assert config.kalibrierung.drift_toleranz_px == 2.0
    assert config.aggregation.glaettung_fenster_frames == 9
    assert config.aggregation.glaettung_ordnung == 2
    assert config.aggregation.max_beschleunigung_m_s2 == 8.0
    assert config.aggregation.sprint_min_geschwindigkeit_m_s == 5.5
    assert config.aggregation.tor_halbbreite_m == 3.66
    assert config.aggregation.heuristik_toleranz_s == 2.0
    # null heisst "noch nicht gemessen" und ist gueltig (AR-11), nie 0.
    assert config.heuristik_guete.pass_praezision is None
    assert config.heuristik_guete.schuss_stichprobe is None
    assert config.heuristik_guete.quelle is None


@pytest.mark.parametrize(
    "sektion,schluessel",
    [("kalibrierung", k) for k in _KALIBRIERUNG_SCHLUESSEL]
    + [("aggregation", k) for k in _AGGREGATION_SCHLUESSEL]
    + [("heuristik_guete", k) for k in _HEURISTIK_GUETE_SCHLUESSEL]
    + [("qualitaet", k) for k in _QUALITAET_SCHLUESSEL]
    + [("nachtraining", k) for k in _NACHTRAINING_SCHLUESSEL]
    + [("ball_sonde", k) for k in _BALL_SONDE_SCHLUESSEL]
    + [("formatspanne", k) for k in _FORMATSPANNE_SCHLUESSEL],
)
def test_load_vision_config_rejects_missing_8_3_key(tmp_path, monkeypatch, sektion, schluessel):
    """Jeder fehlende Schluessel ist ein harter Fehler, der Sektion und Schluessel nennt."""
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v[sektion].pop(schluessel))
    with pytest.raises(vision.VisionConfigError, match=f"{sektion}.{schluessel}"):
        vision.load_vision_config()


@pytest.mark.parametrize(
    "aendere,treffer",
    [
        (lambda v: v["kalibrierung"].update(segmente=0), "segmente"),
        (
            lambda v: v["kalibrierung"].update(segment_ueberlappung_anteil=0.5),
            "segment_ueberlappung_anteil",
        ),
        (
            lambda v: v["kalibrierung"].update(segment_ueberlappung_anteil=-0.1),
            "segment_ueberlappung_anteil",
        ),
        (
            lambda v: v["kalibrierung"].update(min_korrespondenzen_je_segment=9),
            "min_korrespondenzen_je_segment",
        ),
        (
            lambda v: v["aggregation"].update(sprint_min_geschwindigkeit_m_s=12.0),
            "sprint_min_geschwindigkeit_m_s",
        ),
        (
            lambda v: v["aggregation"].update(glaettung_fenster_frames=4),
            "glaettung_fenster_frames",
        ),
        # Ordnung >= Fenster hat im Fenster keine eindeutige Loesung (8.6).
        (
            lambda v: v["aggregation"].update(glaettung_ordnung=9),
            "glaettung_ordnung",
        ),
        # Ordnung == Fenster - 1 legt exakt durch alle Stuetzstellen: die
        # Reihe kaeme unveraendert zurueck und es wuerde still gar nicht
        # geglaettet. Das ist kein gueltiger Parameterstand (8.6-Review).
        (
            lambda v: v["aggregation"].update(glaettung_ordnung=8),
            "glaettung_ordnung",
        ),
    ],
)
def test_load_vision_config_rejects_violated_8_3_guards(tmp_path, monkeypatch, aendere, treffer):
    """Die semantischen Guards fangen Werte ab, die einzeln plausibel aussehen."""
    _geaendertes_domain(tmp_path, monkeypatch, aendere)
    with pytest.raises(vision.VisionConfigError, match=treffer):
        vision.load_vision_config()


def test_load_vision_config_reads_gemessene_heuristik_guete(tmp_path, monkeypatch):
    """Nach dem 8.3B-Gate stehen echte Werte da; Stichproben bleiben Ganzzahlen."""

    def messe(v):
        v["heuristik_guete"].update(
            pass_praezision=0.72,
            pass_stichprobe=188,
            quelle="studie/implementation-artifacts/heuristik-gate-cv.md",
        )

    _geaendertes_domain(tmp_path, monkeypatch, messe)
    guete = vision.load_vision_config().heuristik_guete
    assert guete.pass_praezision == 0.72
    assert guete.pass_stichprobe == 188
    assert guete.quelle.endswith("heuristik-gate-cv.md")


def test_load_vision_config_rejects_negative_heuristik_guete(tmp_path, monkeypatch):
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v["heuristik_guete"].update(pass_recall=-1))
    with pytest.raises(vision.VisionConfigError, match="pass_recall"):
        vision.load_vision_config()


def test_repo_domain_yaml_carries_vision_kalibrierung():
    """Die versionierte configs/domain.yaml traegt die Kalibrierungs-Parameter (Spec 8.3)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    assert set(data["vision"]["kalibrierung"]) == set(_KALIBRIERUNG_SCHLUESSEL)


def test_repo_domain_yaml_carries_vision_aggregation():
    """Die versionierte configs/domain.yaml traegt die Aggregations-Schwellen (Spec 8.3)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    assert set(data["vision"]["aggregation"]) == set(_AGGREGATION_SCHLUESSEL)


def test_repo_domain_yaml_carries_vision_heuristik_guete():
    """Die Messfelder duerfen null sein, aber keines darf verschwinden (AR-11)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    guete = data["vision"]["heuristik_guete"]
    assert set(guete) == set(_HEURISTIK_GUETE_SCHLUESSEL)
    # Story 8.7: die Ball-Guete ist unbelegt, nicht schlecht. null ist die
    # Ausgangslage und traegt die Verweigerung von Ballbesitz, Paessen, Schuessen.
    assert guete["ball_praezision"] is None
    assert guete["ball_recall"] is None
    assert guete["ball_stichprobe"] is None


def test_load_vision_config_reads_nachtraining(tmp_path, monkeypatch):
    """Story 8.8: die Nachtrainings-Parameter haengen als eigene Dataclass am Config."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    nach = vision.load_vision_config().nachtraining
    assert nach.label_min_konfidenz == 0.80
    assert nach.label_frame_schritt == 25
    assert nach.blob_min_flaeche_px == 400
    assert nach.blob_max_flaeche_px == 8000
    assert nach.blob_max_iou_mit_detektion == 0.10
    assert nach.augment_zoom_min == 0.5
    assert nach.augment_zoom_max == 2.0
    assert nach.epochen == 2
    assert nach.batch_kacheln == 4
    assert nach.lernrate == 0.0001
    assert nach.gewichtsverfall == 0.0001
    assert nach.validierungs_anteil == 0.2
    assert nach.gate_precision_min == 0.85
    assert nach.gate_recall_min == 0.80


@pytest.mark.parametrize(
    "aendere,treffer",
    [
        # Vertauschte Zoom-Grenzen zoegen aus einem leeren Intervall.
        (lambda v: v["nachtraining"].update(augment_zoom_min=2.5), "augment_zoom_min"),
        # Vertauschte Blob-Grenzen verwerfen still jeden Kandidaten.
        (
            lambda v: v["nachtraining"].update(blob_min_flaeche_px=9000),
            "blob_min_flaeche_px",
        ),
        (
            lambda v: v["nachtraining"].update(blob_min_hoehe_breite=5.0),
            "blob_min_hoehe_breite",
        ),
        # 1.0 hiesse: alles Validierung, nichts Training.
        (
            lambda v: v["nachtraining"].update(validierungs_anteil=1.0),
            "validierungs_anteil",
        ),
    ],
)
def test_load_vision_config_rejects_violated_nachtraining_guards(
    tmp_path, monkeypatch, aendere, treffer
):
    """Jede Vertauschung, bei der der Lauf sonst still nichts produziert."""
    _geaendertes_domain(tmp_path, monkeypatch, aendere)
    with pytest.raises(vision.VisionConfigError, match=treffer):
        vision.load_vision_config()


def test_repo_domain_yaml_carries_vision_nachtraining():
    """Die versionierte configs/domain.yaml traegt die Nachtrainings-Parameter (Spec 8.8)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    nachtraining = data["vision"]["nachtraining"]
    assert set(nachtraining) == set(_NACHTRAINING_SCHLUESSEL)
    # Die zwei Gate-Boeden aus epics.md Story 8.8 und dem Correct Course
    # 2026-07-26: sie entscheiden ueber Story 8.9 und stehen nur hier.
    assert nachtraining["gate_precision_min"] == 0.85
    assert nachtraining["gate_recall_min"] == 0.80


def test_repo_domain_yaml_carries_vision_qualitaet():
    """Die Schwellen plus die erwartete Personenzahl (Story 8.7, AR-13)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    qualitaet = data["vision"]["qualitaet"]
    assert set(qualitaet) == set(_QUALITAET_SCHLUESSEL)
    assert qualitaet["erwartete_personen"] == 22


def test_load_vision_config_reads_ball_sonde(tmp_path, monkeypatch):
    """Story 8.10: die sieben Schwellen der Sonde haengen als Dataclass am Config."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    sonde = vision.load_vision_config().ball_sonde
    assert sonde.abtast_fps == 5.0
    assert sonde.hintergrund_historie_frames == 250
    assert sonde.hintergrund_varianz_schwelle == 16.0
    assert sonde.min_flaeche_px == 4
    assert sonde.max_flaeche_px == 300
    assert sonde.max_seitenverhaeltnis == 4.0
    assert sonde.treffer_radius_px == 24


def test_load_vision_config_rejects_max_flaeche_unter_min_flaeche(tmp_path, monkeypatch):
    """Vertauschte Flaechen-Grenzen bauen eine Sonde, die per Konstruktion nichts findet."""
    _geaendertes_domain(
        tmp_path, monkeypatch, lambda v: v["ball_sonde"].update(max_flaeche_px=4)
    )
    with pytest.raises(vision.VisionConfigError, match="max_flaeche_px"):
        vision.load_vision_config()


def test_load_vision_config_rejects_seitenverhaeltnis_unter_eins(tmp_path, monkeypatch):
    """Ein Verhaeltnis <= 1 verwirft jeden Blob: die laengere Seite ist nie kuerzer."""
    _geaendertes_domain(
        tmp_path, monkeypatch, lambda v: v["ball_sonde"].update(max_seitenverhaeltnis=1.0)
    )
    with pytest.raises(vision.VisionConfigError, match="max_seitenverhaeltnis"):
        vision.load_vision_config()


def test_repo_domain_yaml_carries_vision_ball_sonde():
    """Die versionierte configs/domain.yaml traegt die Sonden-Schwellen (Spec 8.10)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    sonde = data["vision"]["ball_sonde"]
    assert set(sonde) == set(_BALL_SONDE_SCHLUESSEL)
    # Die Abtastrate ist der einzige belegte Wert der sieben und traegt zugleich
    # den Laufzeitschutz der Sonde (AC-1).
    assert sonde["abtast_fps"] == 5.0


# --- Story 8.14: Formatspanne des Detektors ---------------------------------


def test_load_vision_config_reads_formatspanne(tmp_path, monkeypatch):
    """Story 8.14: die vier Werte der Sonde haengen als Dataclass am Config."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    spanne = vision.load_vision_config().formatspanne
    assert spanne.start_s == 600.0
    assert spanne.klipp_s == 30.0
    assert spanne.kurz_abschnitt_s == 0.5
    assert spanne.klippe_je_format == 7


def test_load_vision_config_requires_formatspanne_section(tmp_path, monkeypatch):
    """Ohne den Block misst die Sonde auf eingebauten Zahlen (AR-13)."""
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v.pop("formatspanne"))
    with pytest.raises(vision.VisionConfigError, match="formatspanne"):
        vision.load_vision_config()


@pytest.mark.parametrize("schluessel", _FORMATSPANNE_SCHLUESSEL)
def test_load_vision_config_rejects_null_formatspanne_wert(tmp_path, monkeypatch, schluessel):
    """0 ist fuer keinen der vier Werte gueltig.

    Ein Klipp von 0 s liest keinen Frame, eine Kurz-Schwelle von 0 s liesse den
    Anteil sehr kurzer Abschnitte per Konstruktion auf 0 fallen, ein Deckel von
    0 Klippen misst nichts, und eine Startzeit von 0 s trifft Anpfiff und
    Kameraschwenk statt laufendem Spiel.
    """
    _geaendertes_domain(
        tmp_path, monkeypatch, lambda v: v["formatspanne"].update({schluessel: 0})
    )
    with pytest.raises(vision.VisionConfigError, match=schluessel):
        vision.load_vision_config()


def test_repo_domain_yaml_carries_vision_formatspanne():
    """Die versionierte configs/domain.yaml traegt die Sonden-Werte (Spec 8.14)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    spanne = data["vision"]["formatspanne"]
    assert set(spanne) == set(_FORMATSPANNE_SCHLUESSEL)
    # Startzeit aus dem Protokoll der 10-Venue-Sichtpruefung (Fenster ab
    # Minute 10), Kurz-Schwelle aus overlay_flackern.py Z. 35. Beide Zahlen
    # halten die Sonde gegen bereits veroeffentlichte Werte vergleichbar.
    assert spanne["start_s"] == 600.0
    assert spanne["kurz_abschnitt_s"] == 0.5
    # Klipp-Laenge und Deckel stammen aus der Laufzeit-Messung T-V1 dieser
    # Story; die Hochrechnung steht als Kommentar neben den Werten.
    assert spanne["klipp_s"] == 30.0
    assert spanne["klippe_je_format"] == 7


_OVERLAY_SCHLUESSEL = ("halte_fenster_s", "fenster_s")


def test_load_vision_config_reads_overlay(tmp_path, monkeypatch):
    """Story 8.12: Halte-Fenster und Abruf-Fenster haengen als Dataclass am Config."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    overlay = vision.load_vision_config().overlay
    assert overlay.halte_fenster_s == 1.0
    assert overlay.fenster_s == 30.0


def test_load_vision_config_requires_overlay_section(tmp_path, monkeypatch):
    """Ohne den Block gaebe es ein Halte-Fenster aus dem Nichts (AR-13)."""
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v.pop("overlay"))
    with pytest.raises(vision.VisionConfigError, match="overlay"):
        vision.load_vision_config()


@pytest.mark.parametrize("schluessel", _OVERLAY_SCHLUESSEL)
def test_load_vision_config_rejects_missing_overlay_key(tmp_path, monkeypatch, schluessel):
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v["overlay"].pop(schluessel))
    with pytest.raises(vision.VisionConfigError, match=f"overlay.{schluessel}"):
        vision.load_vision_config()


@pytest.mark.parametrize("schluessel", _OVERLAY_SCHLUESSEL)
def test_load_vision_config_rejects_overlay_null_fenster(tmp_path, monkeypatch, schluessel):
    """0 s ist kein Fenster: keine Ueberbrueckung bzw. ein Abruf ohne Frames."""
    _geaendertes_domain(
        tmp_path, monkeypatch, lambda v: v["overlay"].update({schluessel: 0})
    )
    with pytest.raises(vision.VisionConfigError, match=schluessel):
        vision.load_vision_config()


def test_repo_domain_yaml_carries_vision_overlay():
    """Die versionierte configs/domain.yaml traegt die Overlay-Fenster (Spec 8.12)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    overlay = data["vision"]["overlay"]
    assert set(overlay) == set(_OVERLAY_SCHLUESSEL)
    # Der gemessene Arbeitspunkt aus befund-overlay-tragfaehigkeit-2026-07-29.md
    # Abschnitt 1: darunter flackert das Overlay, darueber kommt fast nichts mehr
    # dazu. Die Tabelle steht als Begruendung neben dem Wert.
    assert overlay["halte_fenster_s"] == 1.0
    assert overlay["fenster_s"] == 30.0


# --- Story 8.13: Auslieferungsgrenze und gemessene Stauchung -----------------

_STAUCHUNG_SCHLUESSEL = ("laengs", "quer", "median_m", "stichprobe", "quelle")
_STAUCHUNG_QUELLE = (
    "implementation-artifacts/befunde-kalibrierung-out-of-sample-2026-07-28.md"
)


def test_load_vision_config_reads_auslieferung(tmp_path, monkeypatch):
    """Die Grenze des ungefensterten Positionen-Slots haengt als Dataclass am Config."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    assert vision.load_vision_config().auslieferung.positionen_max_zeilen == 50000


def test_load_vision_config_requires_auslieferung_section(tmp_path, monkeypatch):
    """Ohne den Block staende die Grenze im Code statt in der Config (AR-13)."""
    _geaendertes_domain(tmp_path, monkeypatch, lambda v: v.pop("auslieferung"))
    with pytest.raises(vision.VisionConfigError, match="auslieferung"):
        vision.load_vision_config()


def test_load_vision_config_rejects_missing_auslieferung_key(tmp_path, monkeypatch):
    _geaendertes_domain(
        tmp_path, monkeypatch, lambda v: v["auslieferung"].pop("positionen_max_zeilen")
    )
    with pytest.raises(vision.VisionConfigError, match="positionen_max_zeilen"):
        vision.load_vision_config()


@pytest.mark.parametrize("wert", [0, -1])
def test_load_vision_config_rejects_nicht_positive_auslieferungsgrenze(
    tmp_path, monkeypatch, wert
):
    """Eine Grenze von 0 Zeilen verweigerte jeden Lauf, auch den, der heute
    problemlos durchgeht."""
    _geaendertes_domain(
        tmp_path,
        monkeypatch,
        lambda v: v["auslieferung"].update({"positionen_max_zeilen": wert}),
    )
    with pytest.raises(vision.VisionConfigError, match="positionen_max_zeilen"):
        vision.load_vision_config()


def test_load_vision_config_reads_gemessene_stauchung(tmp_path, monkeypatch):
    """Die Zahlen des Stauchungs-Hinweises kommen aus der Config, nicht aus dem Code."""
    _write_domain(tmp_path, monkeypatch, _GUT)
    stauchung = vision.load_vision_config().kalibrierung.gemessene_stauchung
    assert stauchung.laengs == 1.531
    assert stauchung.quer == 2.879
    assert stauchung.median_m == 13.472
    assert stauchung.stichprobe == 11880
    assert stauchung.quelle == _STAUCHUNG_QUELLE


@pytest.mark.parametrize("schluessel", _STAUCHUNG_SCHLUESSEL)
def test_load_vision_config_rejects_missing_stauchung_key(
    tmp_path, monkeypatch, schluessel
):
    """Ein Hinweis mit einer Luecke behauptete eine Messung, die er nicht nennt."""
    _geaendertes_domain(
        tmp_path,
        monkeypatch,
        lambda v: v["kalibrierung"]["gemessene_stauchung"].pop(schluessel),
    )
    with pytest.raises(vision.VisionConfigError, match=schluessel):
        vision.load_vision_config()


@pytest.mark.parametrize("schluessel", ("laengs", "quer", "median_m", "stichprobe"))
def test_load_vision_config_rejects_stauchung_null_wert(
    tmp_path, monkeypatch, schluessel
):
    """0 ist kein Messergebnis dieser Art: ein Faktor 0 bildete das ganze Feld
    auf einen Punkt ab und ein Median 0 waere ein fehlerfreier Fit."""
    _geaendertes_domain(
        tmp_path,
        monkeypatch,
        lambda v: v["kalibrierung"]["gemessene_stauchung"].update({schluessel: 0}),
    )
    with pytest.raises(vision.VisionConfigError, match=schluessel):
        vision.load_vision_config()


def test_load_vision_config_rejects_leere_stauchung_quelle(tmp_path, monkeypatch):
    """Ohne Fundstelle waeren es vier Zahlen ohne Herkunft, genau die Sorte, die
    dieser Befund entfernt."""
    _geaendertes_domain(
        tmp_path,
        monkeypatch,
        lambda v: v["kalibrierung"]["gemessene_stauchung"].update({"quelle": "   "}),
    )
    with pytest.raises(vision.VisionConfigError, match="quelle"):
        vision.load_vision_config()


def test_repo_domain_yaml_carries_vision_auslieferung():
    """Die versionierte configs/domain.yaml traegt die gemessene Grenze (Spec 8.13)."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    auslieferung = data["vision"]["auslieferung"]
    assert set(auslieferung) == {"positionen_max_zeilen"}
    # Groesste Stufe, deren schlechtester Lauf unter 1,0 s Server-Zeit und
    # 25 MB JSON blieb (positionen-auslieferung.json). Die Tabelle steht als
    # Begruendung neben dem Wert.
    assert auslieferung["positionen_max_zeilen"] == 50000


def test_repo_domain_yaml_carries_gemessene_stauchung():
    """Die versionierte configs/domain.yaml traegt die Out-of-Sample-Messung."""
    import yaml

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    stauchung = data["vision"]["kalibrierung"]["gemessene_stauchung"]
    assert set(stauchung) == set(_STAUCHUNG_SCHLUESSEL)
    # Gemessen gegen 11.880 unabhaengige GSR-Paare, kein einziges am Fit
    # beteiligt (befunde-kalibrierung-out-of-sample-2026-07-28.md, Abschnitt 3).
    assert stauchung["laengs"] == 1.531
    assert stauchung["quer"] == 2.879
    assert stauchung["median_m"] == 13.472
    assert stauchung["stichprobe"] == 11880
    assert stauchung["quelle"] == _STAUCHUNG_QUELLE
    # Die Fundstelle muss existieren, sonst nennt der Hinweis ein Dokument, das
    # es nicht gibt.
    assert (repo_domain.parents[1] / "studie" / stauchung["quelle"]).is_file()
