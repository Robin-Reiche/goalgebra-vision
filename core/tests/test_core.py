from pathlib import Path

import pytest

from squadvector_core import PRODUCT_NAME, SNAPSHOT_SCHEMA_VERSION, get_data_dir


def test_product_name_is_goalgebra():
    assert PRODUCT_NAME == "Goalgebra"


def test_snapshot_schema_version_is_four():
    # Story 10.4 hebt die Schema-Version auf 4 (neue Tabelle
    # stats.match_stats_kategorie mit den vollen Team-Kategorien; additive
    # meta.parameters statistik_kategorien und bild_templates).
    assert SNAPSHOT_SCHEMA_VERSION == 4


def test_get_data_dir_uses_env(monkeypatch):
    monkeypatch.setenv("DATA_DIR", "/home/beispiel/eigene-daten")
    assert get_data_dir() == Path("/home/beispiel/eigene-daten")


def test_get_data_dir_default_is_home(monkeypatch):
    monkeypatch.delenv("DATA_DIR", raising=False)
    assert get_data_dir() == Path.home() / "squadvector-data"


def test_get_data_dir_rejects_mnt(monkeypatch):
    monkeypatch.setenv("DATA_DIR", "/mnt/c/x")
    with pytest.raises(ValueError, match="/mnt/"):
        get_data_dir()
