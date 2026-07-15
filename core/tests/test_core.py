from pathlib import Path

import pytest

from squadvector_core import SNAPSHOT_SCHEMA_VERSION, get_data_dir


def test_snapshot_schema_version_is_two():
    # Story 10.2 hebt die Schema-Version auf 2 (neue Spieler-Statistik-Tabellen).
    assert SNAPSHOT_SCHEMA_VERSION == 2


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
