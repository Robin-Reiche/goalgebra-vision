from pathlib import Path

import pytest

from squadvector_core import SNAPSHOT_SCHEMA_VERSION, get_data_dir


def test_snapshot_schema_version_is_three():
    # Story 10.3 hebt die Schema-Version auf 3 (neue Tabellen stats.game_shot,
    # stats.momentum_calibration; additive Spalten game_event.tor_art,
    # game_momentum.datenbasis).
    assert SNAPSHOT_SCHEMA_VERSION == 3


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
