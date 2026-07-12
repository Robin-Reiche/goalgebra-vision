"""API-Tests gegen eine Test-Snapshot-Fixture (ohne Pipeline-Import)."""

import json
import os
from datetime import datetime, timezone

import duckdb
from fastapi.testclient import TestClient

from squadvector_api.main import app

client = TestClient(app)

CUTOFF = "2026-07-12T03:00:00+00:00"


def _write_pointer(data_dir, version, mtime_s=None):
    pointer = data_dir / "snapshots" / "active.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(json.dumps({"version": version}), encoding="utf-8")
    if mtime_s is not None:
        os.utime(pointer, (mtime_s, mtime_s))


def _make_snapshot(data_dir, version="0001_20260712", schema_version=1):
    snap_dir = data_dir / "snapshots" / version
    (snap_dir / "models").mkdir(parents=True)
    con = duckdb.connect(str(snap_dir / "squadvector.duckdb"))
    try:
        for schema in ("core", "stats", "ml", "meta"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute(
            "CREATE TABLE meta.sources (source VARCHAR, cutoff_utc TIMESTAMP, coverage_rows BIGINT)"
        )
        con.execute(
            "INSERT INTO meta.sources VALUES ('clubelo', TIMESTAMP '2026-07-12 00:44:14', 1200), "
            "('sofascore', TIMESTAMP '2026-07-12 00:03:57', 0)"
        )
        con.execute(
            "CREATE TABLE meta.coverage_levels ("
            "source VARCHAR, league VARCHAR, season INTEGER, "
            "fields_total BIGINT, fields_full BIGINT, level VARCHAR)"
        )
        con.execute(
            "INSERT INTO meta.coverage_levels VALUES "
            "('clubelo', 'GER-Bundesliga', 2024, 8, 8, 'voll'), "
            "('clubelo', 'ENG-Premier League', 2024, 8, 3, 'teilweise'), "
            "('clubelo', 'ESP-La Liga', 2021, 8, 0, 'fehlt')"
        )
        con.execute("CREATE TABLE meta.parameters (key VARCHAR, value_json VARCHAR)")
        con.execute(
            "INSERT INTO meta.parameters VALUES "
            "('coverage.voll', '0.9'), ('coverage.teilweise', '0.3'), "
            "('snapshot_keep_last', '5'), "
            "('dq', '{\"outliers\": {\"severity\": \"unkritisch\"}}')"
        )
        con.execute(
            "CREATE TABLE meta.dq_findings ("
            "check_type VARCHAR, severity VARCHAR, table_name VARCHAR, "
            "column_name VARCHAR, measured DOUBLE, threshold DOUBLE, "
            "description VARCHAR)"
        )
        con.execute(
            "INSERT INTO meta.dq_findings VALUES "
            "('outliers', 'unkritisch', 'meta.coverage', 'fill_rate', 1.5, 1.0, "
            "'1 Wert(e) in meta.coverage.fill_rate ueber dem Wertebereich.')"
        )
        con.execute(
            "CREATE TABLE meta.dq_scope ("
            "check_type VARCHAR, target VARCHAR, status VARCHAR, reason VARCHAR)"
        )
        con.execute(
            "INSERT INTO meta.dq_scope VALUES "
            "('duplicates', 'meta.coverage', 'geprueft', NULL), "
            "('minutes_sum', 'stats.player_season_stats.minutes', 'nicht_anwendbar', "
            "'Tabelle stats.player_season_stats existiert im Snapshot nicht.'), "
            "('null_semantics', 'stats.player_season_stats.minutes', 'fehlgeschlagen', "
            "'Check abgebrochen'), "
            "('outliers', 'meta.coverage.fill_rate', 'geprueft', NULL)"
        )
    finally:
        con.close()
    manifest = {
        "snapshot_id": version,
        "schema_version": schema_version,
        "cutoff_utc": CUTOFF,
        "sources": [
            {"source": "clubelo", "cutoff_utc": "2026-07-12T00:44:14+00:00", "coverage_rows": 1200}
        ],
        "coverage": {"rows": 1207, "combinations": 3, "voll": 1, "teilweise": 1, "fehlt": 1},
        "parameters": {"coverage": {"voll": 0.9, "teilweise": 0.3}, "snapshot_keep_last": 5},
    }
    (snap_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    return snap_dir


def test_meta_with_active_snapshot(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    _write_pointer(isolated_data_dir, "0001_20260712")
    body = client.get("/api/meta").json()
    assert body["meta"]["snapshot_id"] == "0001_20260712"
    assert body["meta"]["cutoff_utc"] == CUTOFF
    assert body["meta"]["data_status"] == "Snapshot aktiv"


def test_sources_returns_rows_with_meta_envelope(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/sources")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["snapshot_id"] == "0001_20260712"
    sources = {s["source"]: s for s in body["data"]["sources"]}
    assert sources["clubelo"]["coverage_rows"] == 1200
    assert sources["clubelo"]["cutoff_utc"] == "2026-07-12T00:44:14+00:00"
    assert sources["sofascore"]["coverage_rows"] == 0


def test_coverage_returns_matrix_rows_and_parameters(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    _write_pointer(isolated_data_dir, "0001_20260712")
    body = client.get("/api/data/coverage").json()
    levels = {(r["league"], r["season"]): r["level"] for r in body["data"]["rows"]}
    assert levels[("GER-Bundesliga", 2024)] == "voll"
    assert levels[("ENG-Premier League", 2024)] == "teilweise"
    assert levels[("ESP-La Liga", 2021)] == "fehlt"
    assert body["meta"]["parameters"] == {"voll": 0.9, "teilweise": 0.3}
    assert body["meta"]["cutoff_utc"] == CUTOFF


def test_dq_returns_findings_scope_and_parameters(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/dq")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["snapshot_id"] == "0001_20260712"
    findings = body["data"]["findings"]
    assert len(findings) == 1
    assert findings[0]["severity"] == "unkritisch"
    assert findings[0]["table_name"] == "meta.coverage"
    assert "ueber dem Wertebereich" in findings[0]["description"]
    scope = {(s["check_type"], s["target"]): s for s in body["data"]["scope"]}
    assert scope[("duplicates", "meta.coverage")]["status"] == "geprueft"
    entry = scope[("minutes_sum", "stats.player_season_stats.minutes")]
    assert entry["status"] == "nicht_anwendbar"
    assert "existiert im Snapshot nicht" in entry["reason"]
    # Dritter Scope-Status (P3): gecrashter Check ist 'fehlgeschlagen'.
    crashed = scope[("null_semantics", "stats.player_season_stats.minutes")]
    assert crashed["status"] == "fehlgeschlagen"
    assert crashed["reason"] == "Check abgebrochen"
    # Schwellen/Schweregrade kommen aus meta.parameters, nie aus der Live-Config.
    assert body["data"]["parameters"]["outliers"]["severity"] == "unkritisch"


def test_dq_without_findings_still_shows_scope(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(isolated_data_dir, ["DELETE FROM meta.dq_findings"])
    _write_pointer(isolated_data_dir, "0001_20260712")
    body = client.get("/api/data/dq").json()
    assert body["data"]["findings"] == []
    assert len(body["data"]["scope"]) == 4  # Pruefumfang bleibt sichtbar


def test_dq_findings_sorted_critical_first(isolated_data_dir):
    """P13: gemischte Schweregrade — kritische Befunde stehen vorn."""
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(
        isolated_data_dir,
        [
            "INSERT INTO meta.dq_findings VALUES "
            "('duplicates', 'kritisch', 'meta.coverage', NULL, 2.0, 0.0, "
            "'2 doppelte Zeilen in meta.coverage, erlaubt sind 0.')"
        ],
    )
    _write_pointer(isolated_data_dir, "0001_20260712")
    findings = client.get("/api/data/dq").json()["data"]["findings"]
    assert [f["severity"] for f in findings] == ["kritisch", "unkritisch"]


def test_dq_nan_measured_is_mapped_to_null(isolated_data_dir):
    """P4: NaN-Messwert in der Snapshot-DB — die Response bleibt gueltiges
    JSON, measured ist null."""
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(
        isolated_data_dir,
        ["UPDATE meta.dq_findings SET measured = 'NaN'::DOUBLE"],
    )
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/dq")
    assert response.status_code == 200
    # Gueltiges JSON: das Token NaN darf im Body nie auftauchen.
    assert b"NaN" not in response.content
    finding = response.json()["data"]["findings"][0]
    assert finding["measured"] is None
    assert finding["threshold"] == 1.0


def test_dq_tables_missing_is_defined_state_not_500(isolated_data_dir):
    """P5: Alt-Snapshot von vor Story 1.5 ohne dq-Tabellen — definierte
    Verweigerung mit deutscher Meldung statt englischem Catalog-Fehler."""
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(
        isolated_data_dir, ["DROP TABLE meta.dq_findings", "DROP TABLE meta.dq_scope"]
    )
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/dq")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None
    assert "trägt keinen DQ-Bericht" in body["meta"]["data_status"]
    assert "squadvector-pipeline build" in body["meta"]["data_status"]
    assert "Catalog" not in body["meta"]["data_status"]


def test_dq_garbage_severity_is_defined_state_not_500(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(
        isolated_data_dir,
        ["UPDATE meta.dq_findings SET severity = 'mittel'"],
    )
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/dq")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None


def test_endpoints_answer_defined_without_snapshot(isolated_data_dir):
    for path in ("/api/data/sources", "/api/data/coverage", "/api/data/dq"):
        response = client.get(path)
        assert response.status_code == 200
        body = response.json()
        assert body["data"] is None
        assert body["meta"]["snapshot_id"] is None
        assert body["meta"]["data_status"] == "Kein Snapshot aktiv"
    meta = client.get("/api/meta").json()
    assert meta["meta"]["snapshot_id"] is None
    assert meta["data"]["app_version"]


def test_schema_mismatch_is_refused_with_german_message_not_500(isolated_data_dir):
    _make_snapshot(isolated_data_dir, schema_version=99)
    _write_pointer(isolated_data_dir, "0001_20260712")
    for path in ("/api/meta", "/api/data/sources", "/api/data/coverage"):
        response = client.get(path)
        assert response.status_code == 200
        body = response.json()
        assert body["meta"]["snapshot_id"] is None
        assert "Schema-Version 99" in body["meta"]["data_status"]
    sources = client.get("/api/data/sources").json()
    assert sources["data"] is None


def test_api_detects_pointer_switch_between_requests(isolated_data_dir):
    _make_snapshot(isolated_data_dir, version="0001_20260712")
    _make_snapshot(isolated_data_dir, version="0002_20260712")
    _write_pointer(isolated_data_dir, "0001_20260712", mtime_s=1_000_000_000)
    assert client.get("/api/meta").json()["meta"]["snapshot_id"] == "0001_20260712"
    _write_pointer(isolated_data_dir, "0002_20260712", mtime_s=1_000_000_100)
    assert client.get("/api/meta").json()["meta"]["snapshot_id"] == "0002_20260712"


def _corrupt_snapshot_db(data_dir, statements, version="0001_20260712"):
    con = duckdb.connect(str(data_dir / "snapshots" / version / "squadvector.duckdb"))
    try:
        for stmt in statements:
            con.execute(stmt)
    finally:
        con.close()


def test_broken_parameters_json_is_defined_state_not_500(isolated_data_dir):
    """P4: kaputtes value_json in meta.parameters -> 200 mit data null."""
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(
        isolated_data_dir,
        ["UPDATE meta.parameters SET value_json = '{kaputt' WHERE key = 'coverage.voll'"],
    )
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/coverage")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None
    assert "laesst sich nicht lesen" in body["meta"]["data_status"]


def test_garbage_level_is_defined_state_not_500(isolated_data_dir):
    """P4: level ausserhalb der drei Stufen -> 200 mit data null."""
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(
        isolated_data_dir,
        ["UPDATE meta.coverage_levels SET level = 'unfug' WHERE league = 'GER-Bundesliga'"],
    )
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/coverage")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None


def test_null_coverage_rows_is_defined_state_not_500(isolated_data_dir):
    """P4: NULL in coverage_rows (int(None)) -> 200 mit data null."""
    _make_snapshot(isolated_data_dir)
    _corrupt_snapshot_db(
        isolated_data_dir,
        ["INSERT INTO meta.sources VALUES ('kaputt', NULL, NULL)"],
    )
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/sources")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None


def test_broken_manifest_is_defined_state(isolated_data_dir):
    snap_dir = _make_snapshot(isolated_data_dir)
    (snap_dir / "manifest.json").write_text("{kaputt", encoding="utf-8")
    _write_pointer(isolated_data_dir, "0001_20260712")
    response = client.get("/api/data/sources")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert "JSON" in body["meta"]["data_status"]
