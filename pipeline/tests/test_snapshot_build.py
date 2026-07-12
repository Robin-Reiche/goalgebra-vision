import json
from datetime import datetime, timezone

import duckdb
import pytest
from snapshot_fixtures import domain_yaml, seed_mapping_raw

from squadvector_core.schema import SNAPSHOT_SCHEMA_VERSION, read_pointer
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.jobs import PipelineLockError, pipeline_lock
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot import build as build_mod
from squadvector_pipeline.snapshot.activate import mark_example
from squadvector_pipeline.snapshot.build import build_snapshot

# P13: Netzfrei-Guard fuer alle Build-Tests — der Mapping-Ingest im
# Build darf hier nie ins Netz (Bestand kommt aus seed_mapping_raw).
pytestmark = pytest.mark.usefixtures("no_network")



@pytest.fixture(autouse=True)
def configs_dir(tmp_path, monkeypatch):
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "domain.yaml").write_text(domain_yaml(keep_last=3), encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))
    return cfg


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    # Mapping-Roh-Bestand (1.6): der cache-first-Ingest im Build laedt
    # dann nichts nach — Tests bleiben netzfrei.
    seed_mapping_raw(d)
    return d


def _cov(run_id, source, league, season, field, *, row_count, fill_rate, status="ok"):
    non_null = 0 if fill_rate is None else int(round(fill_rate * row_count))
    return {
        "run_id": run_id,
        "source": source,
        "league": league,
        "season": season,
        "reader": "read_x",
        "field": field,
        "row_count": row_count,
        "non_null_count": non_null,
        "fill_rate": fill_rate,
        "status": status,
        "created_at": datetime.now(timezone.utc),
    }


def _seed_inventory(data_dir):
    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {
            "run_id": "r1",
            "source": "clubelo",
            "status": "ok",
            "started_at": now,
            "finished_at": now,
        }
    )
    store.record_coverage(
        [
            # voll: alle Felder >= 0.90
            _cov("r1", "clubelo", "GER-Bundesliga", 2024, "elo", row_count=100, fill_rate=1.0),
            _cov("r1", "clubelo", "GER-Bundesliga", 2024, "team", row_count=100, fill_rate=0.95),
            # teilweise: ein Feld unter der voll-Grenze, aber ueber teilweise
            _cov("r1", "clubelo", "ENG-Premier League", 2024, "elo", row_count=100, fill_rate=0.5),
            # fehlt: keine Daten
            _cov("r1", "clubelo", "ESP-La Liga", 2024, "elo", row_count=0, fill_rate=None),
            # fehlt: Zeilen vorhanden, aber Spalte fehlt (fill_rate NULL),
            # kein Feld erreicht die teilweise-Grenze
            _cov(
                "r1", "clubelo", "FRA-Ligue 1", 2024, "team",
                row_count=50, fill_rate=None, status="fehlt",
            ),
        ]
    )
    store.record_finding(
        run_id="r1", source="sofascore", probe="heatmap", befund="Heatmap verfuegbar."
    )
    return store


def test_build_creates_layout_manifest_and_activates(data_dir):
    _seed_inventory(data_dir)
    result = build_snapshot(data_dir)

    snap_dir = data_dir / "snapshots" / result.snapshot_id
    assert snap_dir.is_dir()
    assert (snap_dir / "squadvector.duckdb").is_file()
    assert (snap_dir / "models").is_dir()
    assert (snap_dir / "manifest.json").is_file()
    assert read_pointer(data_dir / "snapshots" / "active.json") == result.snapshot_id

    manifest = json.loads((snap_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == SNAPSHOT_SCHEMA_VERSION
    assert manifest["cutoff_utc"].endswith("+00:00")
    by_source = {s["source"]: s for s in manifest["sources"]}
    assert by_source["clubelo"]["cutoff_utc"] is not None
    assert by_source["clubelo"]["coverage_rows"] == 5
    # Quelle nur mit Befund (ohne Coverage) erscheint mit 0 Zeilen
    assert by_source["sofascore"]["coverage_rows"] == 0
    assert manifest["coverage"]["rows"] == 5
    assert manifest["parameters"]["coverage"]["voll"] == 0.90


def test_build_writes_namespaces_and_meta_tables(data_dir):
    _seed_inventory(data_dir)
    result = build_snapshot(data_dir)
    con = duckdb.connect(
        str(data_dir / "snapshots" / result.snapshot_id / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        schemas = {r[0] for r in con.execute("SELECT schema_name FROM duckdb_schemas()").fetchall()}
        assert {"core", "stats", "ml", "meta"} <= schemas
        levels = dict(
            con.execute("SELECT league, level FROM meta.coverage_levels").fetchall()
        )
        assert levels["GER-Bundesliga"] == "voll"
        assert levels["ENG-Premier League"] == "teilweise"
        assert levels["ESP-La Liga"] == "fehlt"
        assert levels["FRA-Ligue 1"] == "fehlt"
        params = dict(con.execute("SELECT key, value_json FROM meta.parameters").fetchall())
        assert json.loads(params["coverage.voll"]) == 0.90
        assert json.loads(params["coverage.teilweise"]) == 0.30
        assert con.execute("SELECT count(*) FROM meta.findings").fetchone()[0] == 1
    finally:
        con.close()


def test_build_increments_laufnr(data_dir):
    _seed_inventory(data_dir)
    first = build_snapshot(data_dir)
    second = build_snapshot(data_dir)
    assert first.snapshot_id.split("_")[0] == "0001"
    assert second.snapshot_id.split("_")[0] == "0002"
    assert read_pointer(data_dir / "snapshots" / "active.json") == second.snapshot_id


def test_aborted_build_leaves_active_untouched_and_no_half_snapshot(data_dir, monkeypatch):
    _seed_inventory(data_dir)
    first = build_snapshot(data_dir)

    def boom(*args, **kwargs):
        raise SnapshotError("Injizierter Testfehler")

    monkeypatch.setattr(build_mod, "_write_manifest", boom)
    with pytest.raises(SnapshotError, match="Injizierter Testfehler"):
        build_snapshot(data_dir)

    # Aktiver Snapshot unveraendert, kein halber Snapshot ausserhalb .staging/
    assert read_pointer(data_dir / "snapshots" / "active.json") == first.snapshot_id
    visible = {
        p.name
        for p in (data_dir / "snapshots").iterdir()
        if p.is_dir() and p.name != ".staging"
    }
    assert visible == {first.snapshot_id}
    # Staging-Rest bleibt liegen und wird vom naechsten Build-Start geraeumt
    staging = data_dir / "snapshots" / ".staging"
    assert any(staging.iterdir())
    monkeypatch.undo()
    build_snapshot(data_dir)
    remaining = [p.name for p in staging.iterdir()]
    assert remaining == []


def test_retention_keeps_last_n_and_protects_active_and_example(data_dir):
    _seed_inventory(data_dir)
    first = build_snapshot(data_dir)
    mark_example(data_dir, first.snapshot_id)
    versions = [first.snapshot_id]
    # Aufraeumen greift nur beim Build-Start: erst der sechste Build sieht
    # fuenf Bestandsversionen und loescht die aelteste ungeschuetzte (0002).
    for _ in range(5):
        versions.append(build_snapshot(data_dir).snapshot_id)

    existing = sorted(
        p.name
        for p in (data_dir / "snapshots").iterdir()
        if p.is_dir() and p.name != ".staging"
    )
    # keep_last=3 plus geschuetzte Beispiel-Version 0001; 0002 ist geloescht
    assert versions[1] not in existing
    assert first.snapshot_id in existing
    assert set(versions[-3:]) <= set(existing)


def test_coverage_levels_boundary_cases(data_dir):
    """P3: dreistufige Regel mit Grenzfaellen — genau auf der voll-Grenze,
    genau auf der teilweise-Grenze, alles unter der teilweise-Grenze."""
    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {"run_id": "r1", "source": "clubelo", "status": "ok", "started_at": now, "finished_at": now}
    )
    store.record_coverage(
        [
            # voll: alle Felder genau auf oder ueber der voll-Grenze (0.90)
            _cov("r1", "clubelo", "L-Voll", 2024, "a", row_count=10, fill_rate=0.90),
            _cov("r1", "clubelo", "L-Voll", 2024, "b", row_count=10, fill_rate=1.0),
            # teilweise: ein Feld genau auf der teilweise-Grenze (0.30)
            _cov("r1", "clubelo", "L-Teil", 2024, "a", row_count=10, fill_rate=0.30),
            # fehlt: alle Felder unter der teilweise-Grenze
            _cov("r1", "clubelo", "L-Fehlt", 2024, "a", row_count=10, fill_rate=0.29),
            _cov("r1", "clubelo", "L-Fehlt", 2024, "b", row_count=10, fill_rate=0.0),
        ]
    )
    result = build_snapshot(data_dir)
    con = duckdb.connect(
        str(data_dir / "snapshots" / result.snapshot_id / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        levels = dict(con.execute("SELECT league, level FROM meta.coverage_levels").fetchall())
    finally:
        con.close()
    assert levels == {"L-Voll": "voll", "L-Teil": "teilweise", "L-Fehlt": "fehlt"}


def test_source_cutoff_follows_contributing_run_not_newer_ok_run(data_dir):
    """P10: der Quellen-Stichtag ist der juengste Lauf, dessen Coverage in
    die uebernommene latest-Coverage eingeflossen ist — nicht ein juengerer
    ok-Lauf ohne Coverage-Zeilen."""
    store = ReportStore(data_dir)
    t1 = datetime(2026, 7, 10, 12, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 7, 11, 12, 0, 0, tzinfo=timezone.utc)
    store.record_run(
        {"run_id": "r1", "source": "clubelo", "status": "ok", "started_at": t1, "finished_at": t1}
    )
    store.record_coverage(
        [_cov("r1", "clubelo", "GER-Bundesliga", 2024, "elo", row_count=10, fill_rate=1.0)]
    )
    # Juengerer ok-Lauf ohne Coverage-Zeilen (z. B. reiner Cache-Treffer)
    store.record_run(
        {"run_id": "r2", "source": "clubelo", "status": "ok", "started_at": t2, "finished_at": t2}
    )
    result = build_snapshot(data_dir)
    by_source = {s["source"]: s for s in result.manifest.sources}
    assert by_source["clubelo"]["cutoff_utc"] == t1.isoformat()


def test_retention_with_corrupt_pointer_deletes_nothing(data_dir):
    """P6: unlesbarer Pointer bricht die Aufbewahrung ab statt den
    Loeschschutz freizugeben."""
    _seed_inventory(data_dir)
    versions = [build_snapshot(data_dir).snapshot_id for _ in range(4)]
    (data_dir / "snapshots" / "example.json").write_text("{kaputt", encoding="utf-8")
    with pytest.raises(SnapshotError, match="Aufbewahrung abgebrochen"):
        build_snapshot(data_dir)  # keep_last=3, wuerde sonst 0001 loeschen
    existing = {
        p.name
        for p in (data_dir / "snapshots").iterdir()
        if p.is_dir() and p.name != ".staging"
    }
    assert set(versions) <= existing


def test_build_lock_refuses_concurrent_run_with_german_message(data_dir):
    """P6/1.7: vereinheitlichtes Pipeline-Lock (data/jobs/.lock) — ein
    zweiter Lauf verweigert definiert, mit Besitzer in der Meldung."""
    _seed_inventory(data_dir)
    with pipeline_lock(data_dir, owner="test-besitzer"):
        with pytest.raises(PipelineLockError, match="Ein anderer Pipeline-Lauf ist aktiv"):
            build_snapshot(data_dir)
        with pytest.raises(PipelineLockError, match="test-besitzer"):
            build_snapshot(data_dir)
    # Das Lock liegt unter data/jobs/, das alte snapshots/.build.lock gibt es nicht mehr
    assert (data_dir / "jobs" / ".lock").is_file()
    assert not (data_dir / "snapshots" / ".build.lock").exists()
    # Nach Freigabe laeuft der Build normal durch
    assert build_snapshot(data_dir).snapshot_id.endswith(datetime.now(timezone.utc).strftime("%Y%m%d"))


def test_build_without_inventory_fails_with_german_message(data_dir):
    with pytest.raises(SnapshotError, match="Inventur"):
        build_snapshot(data_dir)


def test_build_rejects_broken_domain_config(data_dir, configs_dir):
    _seed_inventory(data_dir)
    (configs_dir / "domain.yaml").write_text(
        "coverage:\n  voll: 2.0\n  teilweise: 0.30\nsnapshot_keep_last: 3\n",
        encoding="utf-8",
    )
    with pytest.raises(SnapshotError, match="coverage.voll"):
        build_snapshot(data_dir)


def test_duplicate_yaml_keys_are_rejected_with_german_message(data_dir, configs_dir):
    """P9: doppelte Mapping-Keys wuerden sonst still 'letzter gewinnt' laden."""
    _seed_inventory(data_dir)
    (configs_dir / "domain.yaml").write_text(
        domain_yaml(keep_last=3) + "snapshot_keep_last: 9\n", encoding="utf-8"
    )
    with pytest.raises(SnapshotError, match="doppelter Schluessel 'snapshot_keep_last'"):
        build_snapshot(data_dir)


def test_non_json_serializable_dq_section_fails_with_german_message(data_dir, configs_dir):
    """P8: YAML-Datum in der dq-Sektion (JSON kennt keine Datumstypen) bricht
    mit deutscher Meldung ab statt mit TypeError-Traceback."""
    _seed_inventory(data_dir)
    # Section-Ebene traegt einen freien Key mit YAML-Datum: passiert die
    # Schwellen-Validierung, ist aber nicht JSON-serialisierbar.
    (configs_dir / "domain.yaml").write_text(
        domain_yaml(keep_last=3).replace(
            "  duplicates:\n", "  duplicates:\n    notiz: 2026-01-01\n"
        ),
        encoding="utf-8",
    )
    with pytest.raises(SnapshotError, match="Sektion nicht JSON-serialisierbar"):
        build_snapshot(data_dir)


def test_clean_staging_logs_removed_directories(data_dir, caplog):
    """P7: geraeumte Staging-Reste (auch DQ-blockierte Forensik-Snapshots)
    hinterlassen eine Logzeile mit Verzeichnisname."""
    staging = data_dir / "snapshots" / ".staging" / "0007_20260701"
    staging.mkdir(parents=True)
    with caplog.at_level("INFO", logger="squadvector.snapshot"):
        build_mod._clean_staging(data_dir)
    assert not staging.exists()
    assert any(
        "0007_20260701" in record.getMessage() and "geraeumt" in record.getMessage()
        for record in caplog.records
    )
