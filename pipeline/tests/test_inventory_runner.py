"""Netzfreie Runner-Tests mit synthetischen Quellen: Fehler-Isolation,
Budget-Stopp, Budget-Schaetzung/Nachbuchung, Cache-Snapshot, Coverage-Persistenz."""

import duckdb
import pandas as pd
import polars as pl
import pytest

from squadvector_pipeline.inventory.adapters.base import (
    CoverageUnit,
    FetchContext,
    SoccerdataAdapter,
    SourceAdapter,
)
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.inventory.runner import run_sources
from squadvector_pipeline.inventory.throttle import BudgetExceeded, BudgetGuard, Throttle


class FakeAdapter(SourceAdapter):
    def __init__(self, name, *, error=None, spend=0, budget_key=None):
        cfg = {
            "throttle_seconds": 0.0,
            "leagues": ["GER-Bundesliga"],
            "readers": [{"method": "read_fake", "fields": ["team", "elo"]}],
        }
        if budget_key:
            cfg["budget"] = budget_key
        super().__init__(name, cfg)
        self._error = error
        self._spend = spend

    def fetch(self, leagues, seasons, ctx):
        for _ in range(self._spend):
            ctx.budget.spend(1)
        if self._error is not None:
            raise self._error
        frame = pl.DataFrame({"team": ["A", "B"], "elo": [1500.0, None]})
        yield CoverageUnit("read_fake", leagues[0], seasons[0], frame, ("team", "elo"))


CONFIG = {"seasons": {"default": [2024]}, "budgets": {"grau": 2}}


def test_error_isolation_between_sources(tmp_path):
    store = ReportStore(tmp_path)
    registry = {
        "kaputt": FakeAdapter("kaputt", error=ConnectionError("503 Service Unavailable")),
        "heil": FakeAdapter("heil"),
    }
    outcomes = run_sources(
        ["kaputt", "heil"],
        registry=registry,
        config=CONFIG,
        data_dir=tmp_path,
        store=store,
    )
    assert [o.status for o in outcomes] == ["fehler", "ok"]
    assert "503" in outcomes[0].message
    runs = store.runs()
    assert runs.height == 2  # beide Laeufe protokolliert, kein Gesamtabbruch
    coverage = store.latest_coverage()
    assert coverage.filter(pl.col("source") == "heil").height == 2
    assert coverage.filter(pl.col("source") == "kaputt").height == 0


def test_budget_stop_writes_finding_and_usage(tmp_path):
    store = ReportStore(tmp_path)
    registry = {"grauquelle": FakeAdapter("grauquelle", spend=5, budget_key="grau")}
    outcomes = run_sources(
        ["grauquelle"],
        registry=registry,
        config=CONFIG,
        data_dir=tmp_path,
        store=store,
    )
    assert outcomes[0].status == "budget_stopp"
    assert "Request-Budget erreicht" in outcomes[0].message
    findings = store.findings()
    assert findings.height == 1
    row = findings.row(0, named=True)
    assert row["probe"] == "budget"
    assert "grauquelle" in row["befund"]
    assert "verbrauch=2" in row["detail"]  # Verbrauch protokolliert


def test_null_values_never_become_zero_in_coverage(tmp_path):
    store = ReportStore(tmp_path)
    registry = {"heil": FakeAdapter("heil")}
    run_sources(["heil"], registry=registry, config=CONFIG, data_dir=tmp_path, store=store)
    elo = store.latest_coverage().filter(pl.col("field") == "elo").row(0, named=True)
    assert elo["row_count"] == 2
    assert elo["non_null_count"] == 1  # der NULL-Wert zaehlt nicht als 0
    assert elo["fill_rate"] == 0.5


def _soccerdata_adapter(reader, cache_dir="Grau"):
    adapter = SoccerdataAdapter(
        "grau",
        {
            "reader_class": "Egal",
            "cache_dir": cache_dir,
            "readers": [{"method": "read_fake", "fields": ["team"]}],
        },
    )
    adapter.build_reader = lambda leagues, seasons: reader
    return adapter


def test_budget_estimate_stops_before_reader_call(tmp_path):
    class CountingReader:
        calls = 0

        def read_fake(self):
            CountingReader.calls += 1
            return pd.DataFrame({"team": ["FCB"]})

    adapter = _soccerdata_adapter(CountingReader())
    ctx = FetchContext(
        data_dir=tmp_path, throttle=Throttle(0.0), budget=BudgetGuard("grau", 3)
    )
    with pytest.raises(BudgetExceeded):
        # Schaetzung: 2 Ligen x 2 Saisons = 4 > Budget 3
        list(adapter.fetch(["A", "B"], [2023, 2024], ctx))
    assert CountingReader.calls == 0  # Stopp VOR dem Call


def test_budget_rebooks_file_based_consumption(tmp_path):
    cache = tmp_path / "raw" / "data" / "Grau"
    cache.mkdir(parents=True)

    class WritingReader:
        def read_fake(self):
            for i in range(5):
                (cache / f"f{i}.json").write_text("{}")
            return pd.DataFrame({"team": ["FCB"]})

    adapter = _soccerdata_adapter(WritingReader())
    budget = BudgetGuard("grau", 10)
    ctx = FetchContext(data_dir=tmp_path, throttle=Throttle(0.0), budget=budget)
    units = list(adapter.fetch(["A"], [2024], ctx))
    assert len(units) == 1
    assert budget.estimated == 1
    assert budget.file_based == 5
    assert budget.spent == 5  # 1 geschaetzt plus 4 nachgebucht


class OverwritingAdapter(SourceAdapter):
    """Ueberschreibt eine bestehende Cache-Datei in place (current-season-Fall)."""

    def __init__(self, name):
        super().__init__(name, {"leagues": [], "readers": []})

    def fetch(self, leagues, seasons, ctx):
        target = self.cache_path(ctx.data_dir) / "bestand.csv"
        target.write_text("neuer, laengerer Inhalt")
        yield CoverageUnit("read_fake", None, None, pl.DataFrame({"team": ["A"]}), ("team",))


def test_overwritten_cache_files_count_as_downloads(tmp_path):
    store = ReportStore(tmp_path)
    adapter = OverwritingAdapter("bestand")
    cache = adapter.cache_path(tmp_path)
    cache.mkdir(parents=True)
    (cache / "bestand.csv").write_text("alt")
    outcomes = run_sources(
        ["bestand"], registry={"bestand": adapter}, config=CONFIG,
        data_dir=tmp_path, store=store,
    )
    assert outcomes[0].new_cache_files == 0
    assert outcomes[0].overwritten_cache_files == 1  # in place ueberschrieben = Download


def test_persistence_error_marks_source_failed_but_continues(tmp_path, monkeypatch):
    store = ReportStore(tmp_path)

    def failing(self, rows):
        raise duckdb.Error("kaputt")

    monkeypatch.setattr(ReportStore, "record_coverage", failing)
    registry = {"heil": FakeAdapter("heil"), "auch": FakeAdapter("auch")}
    outcomes = run_sources(
        ["heil", "auch"], registry=registry, config=CONFIG, data_dir=tmp_path, store=store
    )
    assert [o.status for o in outcomes] == ["fehler", "fehler"]  # Schleife lief weiter
    assert "Report-Persistenz fehlgeschlagen" in outcomes[0].message


def test_keyboard_interrupt_writes_abbruch_entry(tmp_path):
    store = ReportStore(tmp_path)
    registry = {"abbruch": FakeAdapter("abbruch", error=KeyboardInterrupt())}
    with pytest.raises(KeyboardInterrupt):
        run_sources(
            ["abbruch"], registry=registry, config=CONFIG, data_dir=tmp_path, store=store
        )
    runs = store.runs()
    assert runs.height == 1
    assert runs.row(0, named=True)["status"] == "abbruch"
