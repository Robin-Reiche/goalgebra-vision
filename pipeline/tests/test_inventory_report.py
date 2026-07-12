import os
import time
from datetime import datetime, timezone

import duckdb
import numpy as np
import pandas as pd
import polars as pl
import pytest

from squadvector_pipeline.inventory.adapters.base import (
    InventoryError,
    season_code_to_start_year,
    to_polars,
)
from squadvector_pipeline.inventory.report import ReportStore, coverage_rows, new_run_id, utc_now


def test_to_polars_maps_nan_and_none_to_null():
    frame = pd.DataFrame(
        {
            "elo": [1500.0, np.nan, 1800.0],
            "team": ["Bayern", None, "Leipzig"],
        },
        index=pd.Index(["a", "b", "c"], name="idx"),
    )
    result = to_polars(frame)
    assert result.get_column("elo").null_count() == 1
    assert result.get_column("team").null_count() == 1
    # Nie 0 statt NULL: die Werte bleiben unangetastet
    assert result.get_column("elo").drop_nulls().to_list() == [1500.0, 1800.0]
    # Index-Level wird Spalte
    assert "idx" in result.columns


def test_to_polars_flattens_multiindex_columns():
    # FBref-Form: Identitaetsspalten als Index, Wertspalten als 2-Level-MultiIndex
    index = pd.MultiIndex.from_tuples(
        [("GER-Bundesliga", "2425", "Bayern")], names=["league", "season", "team"]
    )
    columns = pd.MultiIndex.from_tuples(
        [("Playing Time", "MP"), ("Performance", "Gls"), ("players_used", "")]
    )
    frame = pd.DataFrame([[34, 99, 28]], index=index, columns=columns)
    result = to_polars(frame)
    assert result.columns == [
        "league",
        "season",
        "team",
        "Playing Time/MP",
        "Performance/Gls",
        "players_used",
    ]
    assert result.row(0) == ("GER-Bundesliga", "2425", "Bayern", 34, 99, 28)


def test_to_polars_casts_mixed_object_columns_to_string():
    frame = pd.DataFrame({"mixed": [1, "zwei", None]})
    result = to_polars(frame)
    assert result.get_column("mixed").to_list() == ["1", "zwei", None]


def test_coverage_rows_counts_and_fill_rates():
    frame = pl.DataFrame({"team": ["A", "B", None, "D"], "elo": [1.0, None, None, 4.0]})
    rows = coverage_rows(
        frame,
        ["team", "elo", "gibtsnicht"],
        run_id="r1",
        source="test",
        league="GER-Bundesliga",
        season=2024,
        reader="read_x",
    )
    by_field = {r["field"]: r for r in rows}
    assert by_field["team"]["row_count"] == 4
    assert by_field["team"]["non_null_count"] == 3
    assert by_field["team"]["fill_rate"] == 0.75
    assert by_field["elo"]["non_null_count"] == 2
    assert by_field["gibtsnicht"]["status"] == "fehlt"
    assert by_field["gibtsnicht"]["non_null_count"] == 0
    # Fehlende Spalte: fill_rate NULL, nicht 0.0 (0.0 = "Spalte da, alles NULL")
    assert by_field["gibtsnicht"]["fill_rate"] is None


def test_coverage_rows_empty_frame_has_null_fill_rate():
    rows = coverage_rows(
        pl.DataFrame({"team": pl.Series("team", [], dtype=pl.Utf8)}),
        ["team"],
        run_id="r1",
        source="test",
        league=None,
        season=None,
        reader="read_x",
    )
    assert rows[0]["row_count"] == 0
    assert rows[0]["fill_rate"] is None  # NULL, nie 0


def test_report_store_schema_append_and_latest(tmp_path):
    store = ReportStore(tmp_path)
    old_rows = coverage_rows(
        pl.DataFrame({"team": ["A"]}),
        ["team"],
        run_id=new_run_id(),
        source="test",
        league="L",
        season=2024,
        reader="read_x",
    )
    store.record_coverage(old_rows)
    time.sleep(0.01)
    new_rows = coverage_rows(
        pl.DataFrame({"team": ["A", "B"]}),
        ["team"],
        run_id=new_run_id(),
        source="test",
        league="L",
        season=2024,
        reader="read_x",
    )
    store.record_coverage(new_rows)
    store.record_run(
        {
            "run_id": "r",
            "source": "test",
            "status": "ok",
            "requests": 1,
            "new_cache_files": 0,
            "duration_s": 0.1,
            "started_at": utc_now(),
            "finished_at": utc_now(),
        }
    )
    store.record_finding(run_id="r", source="test", probe="budget", befund="Testbefund")

    latest = store.latest_coverage()
    assert latest.height == 1  # append-only, Report zeigt juengsten Stand
    assert latest.row(0, named=True)["row_count"] == 2
    assert store.runs().height == 1
    assert store.findings().row(0, named=True)["befund"] == "Testbefund"


def test_report_timestamps_roundtrip_utc_regardless_of_session_tz(tmp_path):
    """P1: DuckDB konvertiert tz-aware Datetimes beim INSERT in naive
    TIMESTAMP-Spalten in die Session-Zeitzone. Der Schreibpfad muss deshalb
    UTC-naiv inserten: Insert mit bekanntem UTC-Wert liest denselben Wert
    zurueck, unabhaengig von der Session-Zeitzone."""
    old_tz = os.environ.get("TZ")
    os.environ["TZ"] = "Europe/Berlin"
    time.tzset()
    try:
        store = ReportStore(tmp_path)
        aware = datetime(2026, 7, 11, 23, 18, 37, tzinfo=timezone.utc)
        expected = datetime(2026, 7, 11, 23, 18, 37)  # UTC-naiv in der DB
        store.record_run(
            {
                "run_id": "r-tz",
                "source": "test",
                "status": "ok",
                "started_at": aware,
                "finished_at": aware,
            }
        )
        store.record_coverage(
            [
                {
                    "run_id": "r-tz",
                    "source": "test",
                    "league": "L",
                    "season": 2024,
                    "reader": "read_x",
                    "field": "team",
                    "row_count": 1,
                    "non_null_count": 1,
                    "fill_rate": 1.0,
                    "status": "ok",
                    "created_at": aware,
                }
            ]
        )
        store.record_finding(run_id="r-tz", source="test", probe="p", befund="b")
        con = duckdb.connect(str(store.db_path), read_only=True)
        try:
            assert con.execute(
                "SELECT current_setting('TimeZone')"
            ).fetchone()[0] == "Europe/Berlin"
            assert con.execute(
                "SELECT started_at, finished_at FROM runs WHERE run_id = 'r-tz'"
            ).fetchone() == (expected, expected)
            assert con.execute(
                "SELECT created_at FROM coverage WHERE run_id = 'r-tz'"
            ).fetchone()[0] == expected
            finding_at = con.execute(
                "SELECT created_at FROM findings WHERE run_id = 'r-tz'"
            ).fetchone()[0]
            now_utc_naive = datetime.now(timezone.utc).replace(tzinfo=None)
            assert abs((now_utc_naive - finding_at).total_seconds()) < 60
        finally:
            con.close()
    finally:
        if old_tz is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = old_tz
        time.tzset()


def test_schema_version_mismatch_raises_german(tmp_path):
    store = ReportStore(tmp_path)
    store.record_finding(run_id="r", source="s", probe="p", befund="b")
    con = duckdb.connect(str(store.db_path))
    con.execute("UPDATE schema_version SET version = 99")
    con.close()
    with pytest.raises(InventoryError, match="Schema-Version"):
        store.findings()


def test_legacy_db_is_migrated_and_marked(tmp_path):
    """Bestands-DB ohne Marker: additive Migration, Daten bleiben unangetastet."""
    db = tmp_path / "raw" / "inventory" / "inventory.duckdb"
    db.parent.mkdir(parents=True)
    con = duckdb.connect(str(db))
    con.execute(
        "CREATE TABLE runs (run_id VARCHAR NOT NULL, source VARCHAR NOT NULL, "
        "leagues VARCHAR, seasons VARCHAR, status VARCHAR NOT NULL, message VARCHAR, "
        "requests INTEGER, new_cache_files INTEGER, duration_s DOUBLE, "
        "started_at TIMESTAMP, finished_at TIMESTAMP)"
    )
    con.execute(
        "CREATE TABLE coverage (run_id VARCHAR NOT NULL, source VARCHAR NOT NULL, "
        "league VARCHAR, season INTEGER, reader VARCHAR NOT NULL, field VARCHAR NOT NULL, "
        "row_count BIGINT NOT NULL, non_null_count BIGINT NOT NULL, fill_rate DOUBLE, "
        "status VARCHAR NOT NULL, created_at TIMESTAMP NOT NULL)"
    )
    con.execute(
        "CREATE TABLE findings (run_id VARCHAR NOT NULL, source VARCHAR NOT NULL, "
        "probe VARCHAR NOT NULL, befund VARCHAR NOT NULL, detail VARCHAR, "
        "created_at TIMESTAMP NOT NULL)"
    )
    con.execute(
        "INSERT INTO coverage VALUES "
        "('r0', 'alt', NULL, NULL, 'read_x', 'team', 1, 1, 1.0, 'ok', now())"
    )
    con.close()

    store = ReportStore(tmp_path)
    store.record_run({"run_id": "r1", "source": "neu", "status": "ok"})
    assert store.latest_coverage().filter(pl.col("source") == "alt").height == 1
    con = duckdb.connect(str(db), read_only=True)
    assert con.execute("SELECT version FROM schema_version").fetchone()[0] == 1
    run_columns = [r[0] for r in con.execute("DESCRIBE runs").fetchall()]
    con.close()
    assert "overwritten_cache_files" in run_columns
    assert "requests_estimated" in run_columns
    assert "requests_file_based" in run_columns


def test_season_code_conversion():
    assert season_code_to_start_year("2122") == 2021
    assert season_code_to_start_year("2425") == 2024
    assert season_code_to_start_year("9394") == 1993
    assert season_code_to_start_year("unfug") is None
