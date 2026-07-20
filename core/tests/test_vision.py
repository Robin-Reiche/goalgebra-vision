"""Tests fuer den Vision-Kontrakt (Story 8.1): Config-Loader gegen die
vision-Sektion aus configs/domain.yaml, Analyse-IDs und der Pfad-Guard
von analyse_dir (das ID-Muster ist zugleich der Traversal-Schutz)."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from squadvector_core import vision

_GUT = """
vision:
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
