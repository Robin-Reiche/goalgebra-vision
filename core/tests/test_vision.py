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
    kachelung:
      spalten: 3
      zeilen: 2
      ueberlappung_px: 128
  qualitaet:
    reprojektionsfehler_max_meter: 2.0
    track_abdeckung_min: 0.85
    pass_praezision_min: 0.70
    schuss_praezision_min: 0.60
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


@pytest.mark.parametrize("sektion", ["auswahl_gate", "tracking", "qualitaet"])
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
    assert gate["berichtete_kennzahlen"] == {
        "track_abdeckung": 0.90,
        "id_wechsel_pro_spieler_10min": 1.5,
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
