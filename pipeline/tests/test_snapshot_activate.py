import json
from datetime import datetime, timezone

import pytest
from snapshot_fixtures import domain_yaml, seed_mapping_raw

from squadvector_core.schema import (
    SchemaVersionMismatchError,
    read_pointer,
)
from squadvector_pipeline.cli import main
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.activate import activate, mark_example, write_pointer
from squadvector_pipeline.snapshot.build import build_snapshot

# P13: Netzfrei-Guard fuer alle Build-Tests — der Mapping-Ingest im
# Build darf hier nie ins Netz (Bestand kommt aus seed_mapping_raw).
pytestmark = pytest.mark.usefixtures("no_network")


@pytest.fixture(autouse=True)
def configs_dir(tmp_path, monkeypatch):
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "domain.yaml").write_text(domain_yaml(keep_last=5), encoding="utf-8")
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


def _built_snapshot(data_dir):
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
            {
                "run_id": "r1",
                "source": "clubelo",
                "league": "GER-Bundesliga",
                "season": 2024,
                "reader": "read_x",
                "field": "elo",
                "row_count": 10,
                "non_null_count": 10,
                "fill_rate": 1.0,
                "status": "ok",
                "created_at": now,
            }
        ]
    )
    return build_snapshot(data_dir)


def test_write_pointer_is_atomic_rename_without_temp_leftovers(tmp_path):
    pointer = tmp_path / "active.json"
    write_pointer(pointer, "0001_20260712")
    assert json.loads(pointer.read_text(encoding="utf-8")) == {"version": "0001_20260712"}
    write_pointer(pointer, "0002_20260712")
    assert read_pointer(pointer) == "0002_20260712"
    assert [p.name for p in tmp_path.iterdir() if p.is_file()] == ["active.json"]


def test_activate_unknown_version_raises_german_message(data_dir):
    with pytest.raises(SnapshotError, match="Unbekannte Snapshot-Version"):
        activate(data_dir, "9999_20990101")


@pytest.mark.parametrize(
    "version",
    ["../boese", ".staging/0001_20260712", "0001", "0001_2026071", "kein-snapshot"],
)
def test_activate_and_mark_example_reject_non_version_arguments(data_dir, version):
    """P8: Versions-Argumente muessen dem Muster <laufnr>_<datum> folgen —
    keine Pfade, kein .staging/..."""
    with pytest.raises(SnapshotError, match="Ungueltige Snapshot-Version"):
        activate(data_dir, version)
    with pytest.raises(SnapshotError, match="Ungueltige Snapshot-Version"):
        mark_example(data_dir, version)


def test_validate_accepts_laufnr_beyond_9999(data_dir):
    """P8: Laufnummern ueber 9999 (fuenf und mehr Stellen) sind gueltig."""
    result = _built_snapshot(data_dir)
    wide_dir = data_dir / "snapshots" / "10000_20260712"
    (data_dir / "snapshots" / result.snapshot_id).rename(wide_dir)
    manifest_path = wide_dir / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["snapshot_id"] = "10000_20260712"
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    activate(data_dir, "10000_20260712")
    assert read_pointer(data_dir / "snapshots" / "active.json") == "10000_20260712"


def test_validate_rejects_second_duckdb_file(data_dir):
    """P11: ein Snapshot-Verzeichnis traegt genau eine .duckdb-Datei."""
    result = _built_snapshot(data_dir)
    snap_dir = data_dir / "snapshots" / result.snapshot_id
    (snap_dir / "extra.duckdb").write_bytes(b"")
    with pytest.raises(SnapshotError, match="genau eine .duckdb-Datei"):
        activate(data_dir, result.snapshot_id)


def test_mark_example_writes_example_pointer(data_dir):
    result = _built_snapshot(data_dir)
    mark_example(data_dir, result.snapshot_id)
    assert read_pointer(data_dir / "snapshots" / "example.json") == result.snapshot_id
    # active.json bleibt unangetastet
    assert read_pointer(data_dir / "snapshots" / "active.json") == result.snapshot_id


def test_activate_refuses_schema_mismatch(data_dir):
    result = _built_snapshot(data_dir)
    manifest_path = data_dir / "snapshots" / result.snapshot_id / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["schema_version"] = 99
    manifest_path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(SchemaVersionMismatchError, match="Schema-Version 99"):
        activate(data_dir, result.snapshot_id)
    with pytest.raises(SchemaVersionMismatchError, match="Schema-Version 99"):
        mark_example(data_dir, result.snapshot_id)


def test_cli_mark_example_unknown_version_exits_nonzero(data_dir, capsys):
    exit_code = main(["mark-example", "9999_20990101"])
    assert exit_code != 0
    err = capsys.readouterr().err
    assert "Unbekannte Snapshot-Version" in err


def test_cli_build_and_mark_example_happy_path(data_dir, capsys):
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
    assert main(["build"]) == 0
    out = capsys.readouterr().out
    assert "gebaut und aktiviert" in out
    version = read_pointer(data_dir / "snapshots" / "active.json")
    assert version is not None
    assert main(["mark-example", version]) == 0
    assert read_pointer(data_dir / "snapshots" / "example.json") == version
