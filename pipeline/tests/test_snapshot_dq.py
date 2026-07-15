"""DQ-Gate-Tests (FR-48): beide Gate-Pfade synthetisch, nicht-anwendbar,
crashender Check, kaputte dq-Config. Baut auf dem 1.4-Test-Muster auf
(Inventur-Fixture -> build_snapshot) plus In-Memory-DuckDBs mit
synthetischen Tabellen fuer die Check-Logik."""

import copy
import json
from datetime import datetime, timezone

import duckdb
import pytest
import yaml
from snapshot_fixtures import (
    COMPETITIONS_SECTION_YAML,
    DQ_SECTION_YAML,
    GAME_EVENTS_SECTION_YAML,
    MAPPING_SECTION_YAML,
    MATCH_STATS_SECTION_YAML,
    PLAYER_STATS_SECTION_YAML,
    SOFASCORE_SECTION_YAML,
    STATISTIK_KATEGORIEN_SECTION_YAML,
    seed_mapping_raw,
)

from squadvector_core.schema import read_pointer
from squadvector_pipeline.cli import main
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.build import build_snapshot
from squadvector_pipeline.snapshot.dq import (
    _fmt_pair,
    run_dq_checks,
    validate_dq_config,
    write_dq_tables,
)

# P13: Netzfrei-Guard fuer alle Build-Tests — der Mapping-Ingest im
# Build darf hier nie ins Netz (Bestand kommt aus seed_mapping_raw).
pytestmark = pytest.mark.usefixtures("no_network")


def _default_dq() -> dict:
    return yaml.safe_load(DQ_SECTION_YAML)["dq"]


def _write_domain(cfg_dir, dq) -> None:
    # mapping-, competitions-, match_stats-, game_events-/momentum- und
    # sofascore-/cache-Sektion: der Build validiert sie vor den Checks.
    base = (
        "coverage:\n  voll: 0.90\n  teilweise: 0.30\nsnapshot_keep_last: 3\n"
        + MAPPING_SECTION_YAML
        + COMPETITIONS_SECTION_YAML
        + MATCH_STATS_SECTION_YAML
        + STATISTIK_KATEGORIEN_SECTION_YAML
        + GAME_EVENTS_SECTION_YAML
        + SOFASCORE_SECTION_YAML
        + PLAYER_STATS_SECTION_YAML
    )
    if dq is not None:
        base += yaml.safe_dump({"dq": dq}, allow_unicode=True, sort_keys=False)
    (cfg_dir / "domain.yaml").write_text(base, encoding="utf-8")


@pytest.fixture
def configs_dir(tmp_path, monkeypatch):
    cfg = tmp_path / "configs"
    cfg.mkdir()
    _write_domain(cfg, _default_dq())
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))
    return cfg


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    d = tmp_path / "data"
    d.mkdir()
    monkeypatch.setenv("DATA_DIR", str(d))
    # Mapping-Roh-Bestand (1.6): Build-Ingest bleibt netzfrei (cache-first).
    seed_mapping_raw(d)
    return d


def _cov(run_id, source, league, field, *, fill_rate, row_count=100):
    non_null = 0 if fill_rate is None else int(round(min(fill_rate, 1.0) * row_count))
    return {
        "run_id": run_id,
        "source": source,
        "league": league,
        "season": 2024,
        "reader": "read_x",
        "field": field,
        "row_count": row_count,
        "non_null_count": non_null,
        "fill_rate": fill_rate,
        "status": "ok",
        "created_at": datetime.now(timezone.utc),
    }


def _seed_inventory(data_dir, rows):
    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {
            "run_id": rows[0]["run_id"],
            "source": "clubelo",
            "status": "ok",
            "started_at": now,
            "finished_at": now,
        }
    )
    store.record_coverage(rows)
    return store


def _snapshot_db(data_dir, snapshot_id, *, staging=False):
    root = data_dir / "snapshots" / (".staging" if staging else "")
    return duckdb.connect(str(root / snapshot_id / "squadvector.duckdb"), read_only=True)


# --- Gate-Pfade (Integrationsebene, echtes build_snapshot) ---------------


def test_critical_finding_blocks_activation_and_leaves_staging(data_dir, configs_dir):
    """Kritischer Befund: kein rename, active.json unveraendert, Klartext."""
    _seed_inventory(data_dir, [_cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.0)])
    first = build_snapshot(data_dir)

    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {"run_id": "r2", "source": "clubelo", "status": "ok", "started_at": now, "finished_at": now}
    )
    # Fuellgrad ausserhalb [0, 1]: laut Config kritischer Ausreisser.
    store.record_coverage([_cov("r2", "clubelo", "ENG-Premier League", "elo", fill_rate=1.5)])

    with pytest.raises(SnapshotError, match="DQ-Gate blockiert") as excinfo:
        build_snapshot(data_dir)
    # Deutscher Klartext nennt den Befund, keine Python-Traceback-Weitergabe.
    assert "meta.coverage.fill_rate" in str(excinfo.value)
    assert "ueber dem Wertebereich" in str(excinfo.value)

    # Aktiver Snapshot unveraendert, kein neuer sichtbarer Snapshot.
    assert read_pointer(data_dir / "snapshots" / "active.json") == first.snapshot_id
    visible = {
        p.name
        for p in (data_dir / "snapshots").iterdir()
        if p.is_dir() and p.name != ".staging"
    }
    assert visible == {first.snapshot_id}

    # Der blockierte Snapshot bleibt in .staging, Manifest traegt den Entscheid.
    staged = [p for p in (data_dir / "snapshots" / ".staging").iterdir() if p.is_dir()]
    assert len(staged) == 1
    manifest = json.loads((staged[0] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["dq"]["gate"] == "blockiert"
    assert manifest["dq"]["findings"]["kritisch"] == 1

    # Auch die blockierte Staging-DB traegt Befundbericht und Pruefumfang
    # (Forensik am liegengebliebenen Snapshot).
    con = duckdb.connect(str(staged[0] / "squadvector.duckdb"), read_only=True)
    try:
        assert con.execute("SELECT count(*) FROM meta.dq_findings").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM meta.dq_scope").fetchone()[0] > 0
    finally:
        con.close()


def test_next_build_recovers_after_blocked_gate(data_dir, configs_dir):
    """Recovery: nach einem blockierten Build laeuft der naechste Build mit
    korrigierten Daten durch (Staging geraeumt, neuer Snapshot aktiviert)."""
    _seed_inventory(data_dir, [_cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.5)])
    with pytest.raises(SnapshotError, match="DQ-Gate blockiert"):
        build_snapshot(data_dir)
    assert any((data_dir / "snapshots" / ".staging").iterdir())

    # Korrigierter Bestand: juengerer Lauf ueberdeckt den kaputten Fuellgrad.
    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {"run_id": "r2", "source": "clubelo", "status": "ok", "started_at": now, "finished_at": now}
    )
    store.record_coverage([_cov("r2", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.0)])

    result = build_snapshot(data_dir)
    assert read_pointer(data_dir / "snapshots" / "active.json") == result.snapshot_id
    remaining = list((data_dir / "snapshots" / ".staging").iterdir())
    assert remaining == []


def test_noncritical_finding_activates_with_report(data_dir, configs_dir):
    """Unkritischer Befund aktiviert mit Ausweis in Manifest und Befundbericht."""
    dq = _default_dq()
    # Umklassifikation nur in der Config (AD-9): derselbe Ausreisser ist
    # jetzt unkritisch, das Gate laesst ihn mit Ausweis durch.
    del dq["outliers"]["targets"][0]["severity"]
    _write_domain(configs_dir, dq)
    _seed_inventory(
        data_dir,
        [
            _cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.0),
            _cov("r1", "clubelo", "ENG-Premier League", "elo", fill_rate=1.5),
        ],
    )
    result = build_snapshot(data_dir)

    assert read_pointer(data_dir / "snapshots" / "active.json") == result.snapshot_id
    assert result.manifest.dq["gate"] == "bestanden"
    assert result.manifest.dq["findings"] == {"kritisch": 0, "unkritisch": 1}

    con = _snapshot_db(data_dir, result.snapshot_id)
    try:
        rows = con.execute(
            "SELECT check_type, severity, table_name, column_name, description "
            "FROM meta.dq_findings"
        ).fetchall()
        params = dict(con.execute("SELECT key, value_json FROM meta.parameters").fetchall())
    finally:
        con.close()
    assert rows == [
        (
            "outliers",
            "unkritisch",
            "meta.coverage",
            "fill_rate",
            "1 Wert(e) in meta.coverage.fill_rate ueber dem Wertebereich "
            "(Maximum 1,5, erlaubt bis 1).",
        )
    ]
    # Schwellen und Schweregrade fliessen als meta.parameters mit (AR-13).
    assert json.loads(params["dq"])["outliers"]["severity"] == "unkritisch"


def test_clean_build_reports_scope_with_not_applicable_checks(data_dir, configs_dir):
    """Sauberer Build: 0 Befunde, Gate bestanden, Pruefumfang inkl.
    nicht-anwendbarer Checks (stats-Tabelle existiert noch nicht)."""
    _seed_inventory(data_dir, [_cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.0)])
    result = build_snapshot(data_dir)

    assert result.manifest.dq["gate"] == "bestanden"
    assert result.manifest.dq["findings"] == {"kritisch": 0, "unkritisch": 0}
    scope = {(s["check_type"], s["target"]): s for s in result.manifest.dq["scope"]}
    assert scope[("duplicates", "meta.coverage")]["status"] == "geprueft"
    assert scope[("outliers", "meta.coverage.fill_rate")]["status"] == "geprueft"
    missing = scope[("minutes_sum", "stats.player_season_stats.minutes")]
    assert missing["status"] == "nicht_anwendbar"
    assert "existiert im Snapshot nicht" in missing["reason"]
    # Vollstaendigkeit (Story 10.1): Repo-Default ist ein leeres Fenster —
    # nicht anwendbar, kein Befund, Gate bleibt gruen.
    leer = scope[("completeness", "stats.match_stats")]
    assert leer["status"] == "nicht_anwendbar"
    assert "Kein Backfill-Fenster konfiguriert" in leer["reason"]

    con = _snapshot_db(data_dir, result.snapshot_id)
    try:
        assert con.execute("SELECT count(*) FROM meta.dq_findings").fetchone()[0] == 0
        scope_rows = con.execute(
            "SELECT check_type, status, reason FROM meta.dq_scope ORDER BY check_type"
        ).fetchall()
    finally:
        con.close()
    assert len(scope_rows) == 5
    assert {r[1] for r in scope_rows} == {"geprueft", "nicht_anwendbar"}


def test_crashing_check_becomes_critical_finding_and_blocks(data_dir, configs_dir):
    """Check-Crash (konfigurierte Spalte fehlt in existierender Tabelle):
    konservativ kritischer Befund, Gate blockiert, kein Traceback. Der
    Pruefumfang weist das Ziel als 'fehlgeschlagen' aus, nie als 'geprueft'."""
    dq = _default_dq()
    dq["duplicates"]["targets"][0]["key_columns"] = ["does_not_exist"]
    _write_domain(configs_dir, dq)
    _seed_inventory(data_dir, [_cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.0)])

    with pytest.raises(SnapshotError, match="abgebrochen") as excinfo:
        build_snapshot(data_dir)
    assert read_pointer(data_dir / "snapshots" / "active.json") is None
    # Deutsche Beschreibung mit kompaktem technischem Grund in Klammern.
    assert "konservativ als kritisch" in str(excinfo.value)
    assert "BinderException" in str(excinfo.value)

    staged = [p for p in (data_dir / "snapshots" / ".staging").iterdir() if p.is_dir()]
    manifest = json.loads((staged[0] / "manifest.json").read_text(encoding="utf-8"))
    scope = {(s["check_type"], s["target"]): s for s in manifest["dq"]["scope"]}
    crashed = scope[("duplicates", "meta.coverage")]
    assert crashed["status"] == "fehlgeschlagen"
    assert crashed["reason"] == "Check abgebrochen"


def test_cli_build_exits_nonzero_with_finding_in_clear_text(data_dir, configs_dir, capsys):
    """CLI-Pfad: Gate-Blockade endet Exit != 0 mit Befund im Klartext."""
    _seed_inventory(data_dir, [_cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.5)])
    exit_code = main(["build"])
    captured = capsys.readouterr()
    assert exit_code == 1
    assert "DQ-Gate blockiert" in captured.err
    assert "meta.coverage.fill_rate" in captured.err


def test_missing_dq_section_fails_before_checks(data_dir, configs_dir):
    _write_domain(configs_dir, None)
    _seed_inventory(data_dir, [_cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.0)])
    with pytest.raises(SnapshotError, match="Abschnitt 'dq' fehlt"):
        build_snapshot(data_dir)
    assert read_pointer(data_dir / "snapshots" / "active.json") is None


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (lambda dq: dq.pop("minutes_sum"), "dq.minutes_sum"),
        (lambda dq: dq["duplicates"].__setitem__("severity", "mittel"), "severity"),
        (lambda dq: dq["duplicates"].__setitem__("targets", []), "targets"),
        (
            lambda dq: dq["null_semantics"]["targets"][0].__setitem__("max_zero_share", 2),
            "max_zero_share",
        ),
        (lambda dq: dq["outliers"]["targets"][0].__setitem__("table", "kein_schema"), "table"),
        # P1: severity-Override wird bei jedem Check-Typ validiert.
        (
            lambda dq: dq["duplicates"]["targets"][0].__setitem__("severity", "mittel"),
            "severity",
        ),
        # P2: unbekannter Key innerhalb eines Targets.
        (
            lambda dq: dq["outliers"]["targets"][0].__setitem__("maxx", 1.0),
            "unbekannte",
        ),
        # P4: Schwellen muessen endliche Zahlen sein (.nan/.inf abgelehnt).
        (
            lambda dq: dq["outliers"]["targets"][0].__setitem__("min", float("nan")),
            "endliche Zahl",
        ),
        (
            lambda dq: dq["minutes_sum"]["targets"][0].__setitem__(
                "max_minutes", float("inf")
            ),
            "endliche Zahl",
        ),
        # P10: doppelte Targets (gleiches Label) sind ein Config-Fehler.
        (
            lambda dq: dq["outliers"]["targets"].append(
                dict(dq["outliers"]["targets"][0])
            ),
            "doppelte Targets",
        ),
        # P10: per-Target-max_duplicates wird validiert.
        (
            lambda dq: dq["duplicates"]["targets"][0].__setitem__("max_duplicates", -1),
            "max_duplicates",
        ),
    ],
)
def test_broken_dq_config_fails_before_checks(data_dir, configs_dir, mutate, match):
    dq = _default_dq()
    mutate(dq)
    _write_domain(configs_dir, dq)
    _seed_inventory(data_dir, [_cov("r1", "clubelo", "GER-Bundesliga", "elo", fill_rate=1.0)])
    with pytest.raises(SnapshotError, match=match):
        build_snapshot(data_dir)
    # Der Build bricht vor den Checks ab: nichts wurde sichtbar oder aktiv.
    assert read_pointer(data_dir / "snapshots" / "active.json") is None


# --- Check-Logik (Unit-Ebene, synthetische Tabellen) ---------------------


def _synthetic_con(*, with_stats_rows=None, coverage_rows=None, create_stats=True):
    """In-Memory-DB im Snapshot-Layout mit synthetischen Ziel-Tabellen."""
    con = duckdb.connect()
    for schema in ("meta", "stats"):
        con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    con.execute(
        "CREATE TABLE meta.coverage (source VARCHAR, league VARCHAR, season INTEGER, "
        "reader VARCHAR, field VARCHAR, fill_rate DOUBLE)"
    )
    for row in coverage_rows or []:
        con.execute("INSERT INTO meta.coverage VALUES (?, ?, ?, ?, ?, ?)", row)
    if create_stats:
        con.execute(
            "CREATE TABLE stats.player_season_stats "
            "(player_id INTEGER, season INTEGER, minutes DOUBLE)"
        )
        for row in with_stats_rows or []:
            con.execute("INSERT INTO stats.player_season_stats VALUES (?, ?, ?)", row)
    return con


def test_minutes_sum_reports_band_violations_per_player_season():
    con = _synthetic_con(
        with_stats_rows=[
            (1, 2024, 3500.0),
            (1, 2024, 3000.0),  # Summe 6500 > 6000
            (2, 2024, -5.0),  # Summe -5 < 0
            (3, 2024, None),  # unbekannte Minuten verletzen nichts
            (4, 2024, 900.0),
        ]
    )
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    minutes = [f for f in result.findings if f.check_type == "minutes_sum"]
    assert {(f.measured, f.threshold) for f in minutes} == {(-5.0, 0.0), (6500.0, 6000.0)}
    assert all(f.severity == "unkritisch" for f in minutes)
    assert any("Plausibilitaetsband" in f.description for f in minutes)
    assert result.passed  # unkritisch blockiert nicht


def test_null_semantics_flags_zero_heaping_but_not_null_columns():
    con = _synthetic_con(
        with_stats_rows=[(1, 2024, 0.0), (2, 2024, 0.0), (3, 2024, 0.0), (4, 2024, 90.0)]
    )
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    finding = next(f for f in result.findings if f.check_type == "null_semantics")
    assert finding.measured == 0.75
    assert finding.threshold == 0.25
    assert "NULL-Konvention" in finding.description

    # Spalte nur mit NULL: korrekte Absenz-Kodierung, kein Befund.
    con = _synthetic_con(with_stats_rows=[(1, 2024, None), (2, 2024, None)])
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    assert not [f for f in result.findings if f.check_type == "null_semantics"]


def test_duplicates_counts_surplus_rows_including_null_keys():
    row = ("clubelo", None, 2024, "read_x", "elo", 1.0)
    con = _synthetic_con(coverage_rows=[row, row, row])
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    finding = next(f for f in result.findings if f.check_type == "duplicates")
    assert finding.severity == "kritisch"
    assert finding.measured == 2.0  # 3 Zeilen, 2 ueberzaehlig
    assert finding.threshold == 0.0
    assert "doppelte Zeilen" in finding.description
    assert not result.passed


def test_outliers_severity_override_comes_from_target_config():
    con = _synthetic_con(
        coverage_rows=[("clubelo", "GER-Bundesliga", 2024, "read_x", "elo", -0.2)]
    )
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    finding = next(f for f in result.findings if f.check_type == "outliers")
    assert finding.severity == "kritisch"  # Target-Override schlaegt Typ-Default
    assert finding.measured == pytest.approx(-0.2)
    assert "unter dem Wertebereich" in finding.description


def test_empty_target_table_is_not_applicable_with_reason():
    con = _synthetic_con(with_stats_rows=[])  # stats existiert, ist aber leer
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    scope = {(s.check_type, s.target): s for s in result.scope}
    entry = scope[("minutes_sum", "stats.player_season_stats.minutes")]
    assert entry.status == "nicht_anwendbar"
    assert "ist leer" in entry.reason
    # Coverage-Tabelle ist ebenfalls leer: alles nicht anwendbar, Gate gruen.
    assert result.passed
    assert result.findings == []


def test_validate_dq_config_returns_section_unchanged():
    dq = _default_dq()
    assert validate_dq_config({"dq": copy.deepcopy(dq)}) == dq


def test_unknown_check_type_is_rejected_with_known_types_named():
    """P2: dq.freshness ist kein Check-Typ, der Fehler nennt die bekannten."""
    dq = _default_dq()
    dq["freshness"] = {"severity": "kritisch", "targets": [{"table": "meta.coverage"}]}
    with pytest.raises(SnapshotError) as excinfo:
        validate_dq_config({"dq": dq})
    message = str(excinfo.value)
    assert "dq.freshness" in message
    assert "duplicates, minutes_sum, null_semantics, outliers" in message


def test_duplicates_severity_override_from_target_config():
    """P1: severity-Override wirkt auch bei duplicates (getrimmt validiert)."""
    dq = _default_dq()
    dq["duplicates"]["targets"][0]["severity"] = " unkritisch "
    row = ("clubelo", None, 2024, "read_x", "elo", 1.0)
    con = _synthetic_con(coverage_rows=[row, row])
    result = run_dq_checks(con, validate_dq_config({"dq": dq}))
    con.close()
    finding = next(f for f in result.findings if f.check_type == "duplicates")
    assert finding.severity == "unkritisch"  # Override schlaegt Typ-Default kritisch
    assert result.passed


def test_per_target_max_duplicates_with_exact_boundary():
    """P10/P13: max_duplicates je Target, surplus == max_duplicates erlaubt."""
    dq = _default_dq()
    dq["duplicates"]["targets"][0]["max_duplicates"] = 2
    row = ("clubelo", None, 2024, "read_x", "elo", 1.0)
    # 3 Zeilen = 2 ueberzaehlige: genau auf der Target-Grenze, kein Befund.
    con = _synthetic_con(coverage_rows=[row, row, row])
    result = run_dq_checks(con, validate_dq_config({"dq": copy.deepcopy(dq)}))
    con.close()
    assert not [f for f in result.findings if f.check_type == "duplicates"]
    # 4 Zeilen = 3 ueberzaehlige: ueber der Target-Grenze, Befund.
    con = _synthetic_con(coverage_rows=[row, row, row, row])
    result = run_dq_checks(con, validate_dq_config({"dq": dq}))
    con.close()
    finding = next(f for f in result.findings if f.check_type == "duplicates")
    assert finding.measured == 3.0
    assert finding.threshold == 2.0


def test_exact_thresholds_are_allowed():
    """P13: Grenzwerte exakt auf der Schwelle sind nie ein Befund."""
    con = _synthetic_con(
        coverage_rows=[("clubelo", None, 2024, "read_x", "elo", 1.0)],  # max 1.0
        with_stats_rows=[
            (1, 2024, 6000.0),  # Summe exakt max_minutes
            (2, 2024, 0.0),  # Summe exakt min_minutes, zugleich 1 von 4 Nullen
            (3, 2024, 90.0),
            (4, 2024, 90.0),  # zero_share exakt 1/4 = max_zero_share 0.25
        ],
    )
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    assert result.findings == []
    assert result.passed


def test_crash_scope_status_fehlgeschlagen_and_column_fallback():
    """P3: Crash-Ziel erscheint als 'fehlgeschlagen' (nie 'geprueft'), die
    Beschreibung ist deutsch mit technischem Grund in Klammern, column faellt
    bei minutes_sum auf minutes_column zurueck."""
    dq = _default_dq()
    dq["minutes_sum"]["targets"][0]["season_column"] = "does_not_exist"
    con = _synthetic_con(with_stats_rows=[(1, 2024, 90.0)])
    result = run_dq_checks(con, validate_dq_config({"dq": dq}))
    con.close()
    finding = next(f for f in result.findings if f.check_type == "minutes_sum")
    assert finding.severity == "kritisch"
    assert finding.column_name == "minutes"  # Fallback auf minutes_column
    assert finding.measured is None
    assert "abgebrochen" in finding.description
    assert "konservativ als kritisch" in finding.description
    assert "(BinderException" in finding.description
    entry = next(s for s in result.scope if s.check_type == "minutes_sum")
    assert entry.status == "fehlgeschlagen"
    assert entry.reason == "Check abgebrochen"
    assert not result.passed


def test_nan_measured_value_is_written_as_null():
    """P4: NaN-Messwert (NaN-fill_rate zaehlt in DuckDB als > max) landet
    als NULL in meta.dq_findings, nie als NaN."""
    con = _synthetic_con(
        coverage_rows=[("clubelo", None, 2024, "read_x", "elo", float("nan"))]
    )
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    finding = next(f for f in result.findings if f.check_type == "outliers")
    assert finding.measured != finding.measured  # NaN aus der DB
    write_dq_tables(con, result)
    measured, threshold = con.execute(
        "SELECT measured, threshold FROM meta.dq_findings WHERE check_type = 'outliers'"
    ).fetchone()
    con.close()
    assert measured is None
    assert threshold == 1.0


def test_fmt_pair_keeps_boundary_findings_distinguishable():
    """P6: kollidieren Messwert und Schwelle nach Formatierung, bekommen
    beide repr-nahe Praezision statt eines widerspruechlichen Texts."""
    assert _fmt_pair(6000.4, 6000.0) == ("6000,4", "6000")
    measured_text, threshold_text = _fmt_pair(6000.0000004, 6000.0)
    assert measured_text != threshold_text
    assert threshold_text == "6000,0"
    assert measured_text.startswith("6000,000000")
    # Gleiche Werte duerfen weiter gleich aussehen.
    assert _fmt_pair(0.25, 0.25) == ("0,25", "0,25")


def test_existence_probe_covers_views():
    """P12: eine View als Ziel gilt als existent (information_schema.tables),
    der Check laeuft statt 'nicht_anwendbar' zu melden."""
    con = duckdb.connect()
    for schema in ("meta", "stats"):
        con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    con.execute(
        "CREATE TABLE meta.coverage (source VARCHAR, league VARCHAR, season INTEGER, "
        "reader VARCHAR, field VARCHAR, fill_rate DOUBLE)"
    )
    con.execute("INSERT INTO meta.coverage VALUES ('clubelo', NULL, 2024, 'read_x', 'elo', 1.0)")
    con.execute(
        "CREATE VIEW stats.player_season_stats AS "
        "SELECT 1 AS player_id, 2024 AS season, 90.0 AS minutes"
    )
    result = run_dq_checks(con, validate_dq_config({"dq": _default_dq()}))
    con.close()
    scope = {(s.check_type, s.target): s for s in result.scope}
    assert scope[("minutes_sum", "stats.player_season_stats.minutes")].status == "geprueft"


# --- Vollstaendigkeit (Story 10.1) ---------------------------------------

_FENSTER = {("L1", 2024)}
_TOURNAMENTS = {"L1", "GB1", "ES1", "IT1", "FR1"}


def _completeness_db(spiele, stats_game_ids):
    """core.game plus stats.match_stats mit den gewuenschten game_ids.

    core.game traegt home_club_name/away_club_name (Nenner-Bedingung des
    Checks): _liga_spiele belegt sie, ein Spiel ohne Teamnamen setzt sie auf
    NULL und faellt so aus dem Nenner.
    """
    con = duckdb.connect()
    for schema in ("core", "stats", "meta"):
        con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    con.execute(
        "CREATE TABLE core.game (game_id BIGINT, competition_id VARCHAR, "
        "season BIGINT, round VARCHAR, date DATE, status VARCHAR, "
        "home_club_name VARCHAR, away_club_name VARCHAR)"
    )
    con.executemany(
        "INSERT INTO core.game VALUES (?, ?, ?, ?, ?, ?, ?, ?)", spiele
    )
    con.execute("CREATE TABLE stats.match_stats (game_id BIGINT, periode VARCHAR)")
    if stats_game_ids:
        con.executemany(
            "INSERT INTO stats.match_stats VALUES (?, 'gesamt')",
            [[gid] for gid in stats_game_ids],
        )
    # Die generischen Checks brauchen ihre Ziel-Tabelle nicht: fehlende
    # Tabellen melden 'nicht_anwendbar'.
    con.execute(
        "CREATE TABLE meta.coverage (source VARCHAR, league VARCHAR, season INTEGER, "
        "reader VARCHAR, field VARCHAR, fill_rate DOUBLE)"
    )
    con.execute("INSERT INTO meta.coverage VALUES ('clubelo', NULL, 2024, 'r', 'elo', 1.0)")
    return con


def _liga_spiele(liga, saison, anzahl, *, runde="1. Matchday", status="beendet"):
    return [
        [1000 + i, liga, saison, runde, "2024-08-24", status, "Heim", "Gast"]
        for i in range(anzahl)
    ]


def _completeness(con, *, fenster=_FENSTER, tournaments=_TOURNAMENTS):
    result = run_dq_checks(
        con,
        validate_dq_config({"dq": _default_dq()}),
        fenster=fenster,
        tournaments=tournaments,
    )
    con.close()
    return result


def test_completeness_unterdeckung_im_fenster_ist_kritisch():
    """Halb gefuellte stats.match_stats im Fenster: kritischer Befund, Gate rot
    — wo es heute gruen waere."""
    con = _completeness_db(_liga_spiele("L1", 2024, 10), [1000, 1001, 1002, 1003, 1004])
    result = _completeness(con)
    befund = [f for f in result.findings if f.check_type == "completeness"]
    assert len(befund) == 1
    assert befund[0].severity == "kritisch"
    assert befund[0].measured == 0.5
    assert not result.passed
    assert result.gate == "blockiert"
    assert "L1 2024" in befund[0].description


def test_completeness_volle_abdeckung_ist_gruen():
    con = _completeness_db(_liga_spiele("L1", 2024, 10), list(range(1000, 1010)))
    result = _completeness(con)
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    assert result.passed
    scope = {s.target: s for s in result.scope if s.check_type == "completeness"}
    assert scope["stats.match_stats [L1 2024]"].status == "geprueft"


def test_completeness_saison_ausserhalb_des_fensters_ist_nicht_anwendbar():
    """2021/22 hat keine Backfill-Stufe: kein Befund, Gate gruen."""
    con = _completeness_db(_liga_spiele("L1", 2021, 10), [])
    result = _completeness(con)
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    scope = [s for s in result.scope if s.check_type == "completeness"]
    # Nur die Fenster-Kombination wird geprueft, 2021 taucht gar nicht auf.
    assert [s.target for s in scope] == ["stats.match_stats [L1 2024]"]
    assert scope[0].status == "nicht_anwendbar"
    assert "Keine strukturell erreichbaren Spiele" in scope[0].reason
    assert result.passed


def test_completeness_liga_ohne_turnier_id_ist_nicht_anwendbar():
    """L2 hat keine Sofascore-Turnier-ID: nicht anwendbar statt Dauer-Rot.
    Die Validierungsbasis ist match_stats.tournaments, nicht
    mapping.register.competitions (das L2 und L3 enthaelt)."""
    con = _completeness_db(_liga_spiele("L2", 2024, 10), [])
    result = _completeness(con, fenster={("L2", 2024)})
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    scope = [s for s in result.scope if s.check_type == "completeness"]
    assert scope[0].status == "nicht_anwendbar"
    assert "keine Sofascore-Turnier-ID" in scope[0].reason
    assert result.passed


def test_completeness_leeres_fenster_ist_nicht_anwendbar():
    """Repo-Default fenster: []: kein Ziel, kein Befund, Gate gruen."""
    con = _completeness_db(_liga_spiele("L1", 2024, 10), [])
    result = _completeness(con, fenster=set())
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    scope = [s for s in result.scope if s.check_type == "completeness"]
    assert scope[0].status == "nicht_anwendbar"
    assert "Kein Backfill-Fenster konfiguriert" in scope[0].reason
    assert result.passed


def test_completeness_relegationsspiele_nicht_im_nenner():
    """Sonderrunden ohne Spieltags-Label haben keinen Quell-Discovery-Pfad:
    sie gehoeren nicht in den Nenner — sonst haette die Abdeckung ein
    Dauer-Maximum unter 1 und das Gate stuende rot ohne moegliche Abhilfe."""
    spiele = _liga_spiele("L1", 2024, 9)
    spiele.append(
        [2000, "L1", 2024, "Relegation 1st leg", "2024-08-24", "beendet", "Heim", "Gast"]
    )
    # Nur die neun Spieltags-Spiele haben Statistik: 9/9, nicht 9/10.
    con = _completeness_db(spiele, list(range(1000, 1009)))
    result = _completeness(con)
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    assert result.passed


def test_completeness_nicht_beendete_spiele_nicht_im_nenner():
    """Nur beendete Spiele sind strukturell erreichbar."""
    spiele = _liga_spiele("L1", 2024, 5)
    spiele += [
        [3000 + i, "L1", 2024, "1. Matchday", "2024-08-24", "anstehend", "Heim", "Gast"]
        for i in range(5)
    ]
    con = _completeness_db(spiele, list(range(1000, 1005)))
    result = _completeness(con)
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    assert result.passed


def test_completeness_spiele_ohne_teamnamen_nicht_im_nenner():
    """Spiele ohne home/away_club_name sind nie Backfill-Ziel (match_stats
    filtert darauf) und gehoeren nicht in den Nenner (M3)."""
    spiele = _liga_spiele("L1", 2024, 8)
    # Zwei Spiele ohne Teamnamen: nie Ziel, nicht im Nenner -> 8/8, nicht 8/10.
    spiele += [
        [4000 + i, "L1", 2024, "1. Matchday", "2024-08-24", "beendet", None, None]
        for i in range(2)
    ]
    con = _completeness_db(spiele, list(range(1000, 1008)))
    result = _completeness(con)
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    assert result.passed


def test_completeness_quellseitig_leere_spiele_nicht_im_nenner():
    """Spiele, fuer die die Quelle strukturell nichts hat (404-Marker), koennen
    nie eine Zeile bekommen und fallen aus dem Nenner (M3) — sonst stuende ein
    Fenster mit solchen Spielen dauerhaft rot, ohne moegliche Abhilfe."""
    con = _completeness_db(_liga_spiele("L1", 2024, 10), list(range(1000, 1009)))
    # 9 von 10 haben Statistik. Das eine offene Spiel ist quellseitig leer:
    # aus dem Nenner -> 9/9 statt 9/10, Gate gruen.
    result = run_dq_checks(
        con,
        validate_dq_config({"dq": _default_dq()}),
        fenster=_FENSTER,
        tournaments=_TOURNAMENTS,
        # Endpunkt-spezifisch je Ziel-Tabelle (H3): der statistics-Leermarker
        # zaehlt fuer stats.match_stats.
        quellseitig_leer={"stats.match_stats": {1009}},
    )
    con.close()
    assert [f for f in result.findings if f.check_type == "completeness"] == []
    assert result.passed


def test_completeness_leere_zieltabelle_im_fenster_ist_rot():
    """Eine LEERE Ziel-Tabelle im Fenster ist der schwerste Befund (Abdeckung
    0), nicht 'nicht anwendbar' — das ist der eigene Scope-Pfad des Checks."""
    con = _completeness_db(_liga_spiele("L1", 2024, 10), [])
    result = _completeness(con)
    befund = [f for f in result.findings if f.check_type == "completeness"]
    assert len(befund) == 1
    assert befund[0].measured == 0.0
    assert not result.passed


def test_completeness_fehlender_config_abschnitt_liefert_snapshot_error():
    """Defensiver Config-Zugriff: eine dq-Config ohne completeness liefert die
    deutsche SnapshotError, nie einen nackten KeyError."""
    dq = _default_dq()
    dq.pop("completeness")
    con = _completeness_db(_liga_spiele("L1", 2024, 1), [])
    try:
        with pytest.raises(SnapshotError, match="dq.completeness fehlt"):
            run_dq_checks(con, dq, fenster=_FENSTER, tournaments=_TOURNAMENTS)
    finally:
        con.close()


@pytest.mark.parametrize(
    "target, fehler",
    [
        ({"table": "stats.match_stats", "min_coverage": 0.9}, "game_column"),
        (
            {"table": "stats.match_stats", "game_column": "game_id", "min_coverage": 1.5},
            "zwischen 0 und 1",
        ),
        (
            {"table": "stats.match_stats", "game_column": "game_id"},
            "min_coverage",
        ),
    ],
)
def test_validate_completeness_deutsche_fehler(target, fehler):
    dq = _default_dq()
    dq["completeness"]["targets"] = [target]
    with pytest.raises(SnapshotError, match=fehler):
        validate_dq_config({"dq": dq})


# --- Zero-vs-NULL-Vertrag (Story 10.2) ---------------------------------------

from pathlib import Path  # noqa: E402

from squadvector_pipeline.snapshot.player_stats import (  # noqa: E402
    pruefe_null_semantics_disjunkt,
    validate_spalten_klassen_config,
)

_REPO_DOMAIN = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"


def _repo_domain() -> dict:
    return yaml.safe_load(_REPO_DOMAIN.read_text(encoding="utf-8"))


def test_repo_null_semantics_targets_disjunkt_von_r1_spalten():
    """Keine R1-Ereigniszaehler-Spalte steht als target in dq.null_semantics."""
    pruefe_null_semantics_disjunkt(_repo_domain())  # kein Fehler auf dem Repo-Config


def test_null_semantics_target_auf_r1_spalte_bricht():
    domain = {
        "spalten_klassen": {"r1_ereigniszaehler": ["tore", "paesse_gesamt"]},
        "dq": {
            "null_semantics": {
                "targets": [
                    {"table": "stats.player_match_stats", "column": "tore"}
                ]
            }
        },
    }
    with pytest.raises(SnapshotError, match="R1-Ereigniszaehler"):
        pruefe_null_semantics_disjunkt(domain)


def test_repo_spalten_klassen_deckt_alle_statistik_spalten():
    validate_spalten_klassen_config(_repo_domain())  # vollstaendig und disjunkt


def test_repo_game_shot_und_game_momentum_sind_completeness_ziele():
    """Story 10.3: stats.game_shot und stats.game_momentum stehen als
    Vollstaendigkeits-Ziele in der Repo-Config, mit game_id als game_column."""
    targets = _repo_domain()["dq"]["completeness"]["targets"]
    ziele = {t["table"]: t for t in targets}
    assert "stats.game_shot" in ziele
    assert "stats.game_momentum" in ziele
    assert ziele["stats.game_shot"]["game_column"] == "game_id"
    assert ziele["stats.game_momentum"]["game_column"] == "game_id"


def test_repo_game_shot_xg_ist_kein_null_semantics_ziel():
    """Story 10.3: game_shot.xg folgt dem R3-Vertrag (0 in xG-Saison, NULL
    sonst) und darf nie als Null-Anteils-Ziel stehen (sonst wuerden legitime
    Nullen geflaggt)."""
    targets = _repo_domain()["dq"]["null_semantics"]["targets"]
    assert not [
        t for t in targets
        if t.get("table") == "stats.game_shot" and t.get("column") == "xg"
    ]
    # Auch der game_shot-Duplikat-Schluessel ist (game_id, shot_id).
    dup = {t["table"]: t for t in _repo_domain()["dq"]["duplicates"]["targets"]}
    assert dup["stats.game_shot"]["key_columns"] == ["game_id", "shot_id"]


def test_spalten_klassen_bricht_bei_doppelter_klassifikation():
    domain = _repo_domain()
    # "tore" zusaetzlich in r2 -> doppelte Klasse.
    domain["spalten_klassen"]["r2_messgroessen"] = [
        *domain["spalten_klassen"]["r2_messgroessen"],
        "tore",
    ]
    with pytest.raises(SnapshotError, match="doppelt klassifiziert"):
        validate_spalten_klassen_config(domain)
