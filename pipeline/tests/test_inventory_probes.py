"""Netzfreie Probe-Tests: Fehler-Isolation, korrupter Cache, Datums-Guard."""

import gzip
import urllib.request

import pytest

from squadvector_pipeline.inventory import probes
from squadvector_pipeline.inventory.report import ReportStore

GAMES_HEADER = "game_id,competition_id,season,round,date,home_club_id,away_club_id\n"


class FakeResponse:
    def __init__(self, payload: bytes):
        self.payload = payload
        self.headers = {"Last-Modified": "Testdatum"}

    def read(self) -> bytes:
        return self.payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_probe_tm_game_ids_records_error_finding_instead_of_traceback(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError("Netz weg")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    store = ReportStore(tmp_path)
    outcome = probes.probe_tm_game_ids(tmp_path, store, {})
    assert outcome.status == "fehler"
    assert "Verprobung fehlgeschlagen" in outcome.befund
    assert store.runs().row(0, named=True)["status"] == "fehler"
    assert "Verprobung fehlgeschlagen" in store.findings().row(0, named=True)["befund"]


def test_probe_tm_game_ids_reloads_corrupt_cache_once(tmp_path, monkeypatch):
    target = tmp_path / "raw" / "transfermarkt" / "probe" / "games.csv.gz"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"kein gzip")  # korrupter Bestand
    payload = gzip.compress(
        (GAMES_HEADER + "1,GB1,2024,1,2999-01-01,1,2\n").encode()
    )
    calls = {"n": 0}

    def fake_urlopen(*args, **kwargs):
        calls["n"] += 1
        return FakeResponse(payload)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    store = ReportStore(tmp_path)
    outcome = probes.probe_tm_game_ids(tmp_path, store, {})
    assert outcome.status == "ok"
    assert calls["n"] == 1  # genau ein Neu-Download
    assert "VERFUEGBAR" in outcome.befund
    run = store.runs().row(0, named=True)
    assert run["new_cache_files"] == 2  # gz plus Meta-Datei real geschrieben


def test_probe_tm_game_ids_guards_untyped_date_column(tmp_path, monkeypatch):
    target = tmp_path / "raw" / "transfermarkt" / "probe" / "games.csv.gz"
    target.parent.mkdir(parents=True)
    target.write_bytes(
        gzip.compress((GAMES_HEADER + "1,GB1,2024,1,irgendwann,1,2\n").encode())
    )

    def boom(*args, **kwargs):  # es darf kein Request rausgehen (Cache-Treffer)
        raise AssertionError("unerwarteter Download")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    store = ReportStore(tmp_path)
    outcome = probes.probe_tm_game_ids(tmp_path, store, {})
    assert outcome.status == "ok"  # unparsebares Datum ist Negativ-Befund, kein Fehler
    assert "NICHT verfuegbar" in outcome.befund


def test_probe_heatmap_all_leagues_failing_is_fehler(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise ConnectionError("Sofascore nicht erreichbar")

    monkeypatch.setattr(probes, "_sofascore_get", boom)
    store = ReportStore(tmp_path)
    outcome = probes.probe_heatmap(tmp_path, store, {})
    assert outcome.status == "fehler"
    assert "Verprobung fehlgeschlagen" in outcome.befund
    assert store.runs().row(0, named=True)["status"] == "fehler"


def test_probe_tm_game_ids_reads_throttle_and_budget_from_config(tmp_path, monkeypatch):
    target = tmp_path / "raw" / "transfermarkt" / "probe" / "games.csv.gz"
    target.parent.mkdir(parents=True)
    target.write_bytes(gzip.compress(GAMES_HEADER.encode()))
    config = {
        "budgets": {"transfermarkt_api": 10},
        "sources": {"transfermarkt": {"throttle_seconds": 0.2, "budget": "transfermarkt_api"}},
    }
    captured = {}
    original = probes.Throttle

    def spy_throttle(min_interval, *args, **kwargs):
        captured["interval"] = min_interval
        return original(min_interval, *args, **kwargs)

    monkeypatch.setattr(probes, "Throttle", spy_throttle)
    store = ReportStore(tmp_path)
    outcome = probes.probe_tm_game_ids(tmp_path, store, config)
    assert outcome.status == "ok"
    assert captured["interval"] == pytest.approx(1.0)  # Floor 1.0 bleibt bindend