import json
import shutil
from datetime import datetime, timezone

import pytest
from snapshot_fixtures import domain_yaml, seed_mapping_raw

from squadvector_core.schema import SchemaVersionMismatchError, read_pointer
from squadvector_pipeline.cli import main
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.build import build_snapshot
from squadvector_pipeline.snapshot.seed import seed_import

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
def seed_dir(tmp_path):
    """Baut einen echten Snapshot und legt ihn als seed/-Kopie ab."""
    source_data = tmp_path / "quelle"
    source_data.mkdir()
    # Mapping-Roh-Bestand (1.6): Build-Ingest bleibt netzfrei (cache-first).
    seed_mapping_raw(source_data)
    store = ReportStore(source_data)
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
    result = build_snapshot(source_data)
    seed = tmp_path / "seed"
    seed.mkdir()
    shutil.copytree(result.path, seed / result.snapshot_id)
    # P2: leeres models/ ist nur mit .gitkeep git-trackbar — der Import
    # toleriert die Datei und kopiert sie mit.
    (seed / result.snapshot_id / "models" / ".gitkeep").write_text("", encoding="utf-8")
    (seed / "README.md").write_text("Testkopie", encoding="utf-8")
    return seed


@pytest.fixture
def fresh_data_dir(tmp_path, monkeypatch):
    d = tmp_path / "frisch"
    d.mkdir()
    monkeypatch.setenv("DATA_DIR", str(d))
    return d


def test_seed_import_copies_and_activates(seed_dir, fresh_data_dir):
    version = seed_import(fresh_data_dir, seed_dir)
    snap_dir = fresh_data_dir / "snapshots" / version
    assert (snap_dir / "squadvector.duckdb").is_file()
    assert (snap_dir / "models").is_dir()
    assert (snap_dir / "manifest.json").is_file()
    assert read_pointer(fresh_data_dir / "snapshots" / "active.json") == version


def test_seed_import_is_idempotent(seed_dir, fresh_data_dir):
    first = seed_import(fresh_data_dir, seed_dir)
    second = seed_import(fresh_data_dir, seed_dir)
    assert first == second
    assert read_pointer(fresh_data_dir / "snapshots" / "active.json") == first


def test_seed_import_replaces_invalid_existing_copy(seed_dir, fresh_data_dir):
    """P14: der Idempotenz-Zweig validiert den Zielbestand und ersetzt ihn
    bei Invaliditaet durch eine frische Kopie."""
    version = seed_import(fresh_data_dir, seed_dir)
    target_db = fresh_data_dir / "snapshots" / version / "squadvector.duckdb"
    target_db.unlink()  # halber Bestand: DuckDB fehlt
    again = seed_import(fresh_data_dir, seed_dir)
    assert again == version
    assert target_db.is_file()
    assert read_pointer(fresh_data_dir / "snapshots" / "active.json") == version


def test_seed_import_ignores_non_version_directories(seed_dir, fresh_data_dir):
    """P14: nur Verzeichnisse im Versions-Muster sind Kandidaten."""
    bogus = seed_dir / "zzz-kein-snapshot"
    bogus.mkdir()
    (bogus / "manifest.json").write_text("{kaputt", encoding="utf-8")
    version = seed_import(fresh_data_dir, seed_dir)
    assert read_pointer(fresh_data_dir / "snapshots" / "active.json") == version


def test_seed_import_without_seed_snapshot_fails_german(tmp_path, fresh_data_dir):
    empty_seed = tmp_path / "leer"
    empty_seed.mkdir()
    with pytest.raises(SnapshotError, match="Kein Beispiel-Snapshot"):
        seed_import(fresh_data_dir, empty_seed)


def test_seed_import_refuses_schema_mismatch_without_half_state(seed_dir, fresh_data_dir):
    version_dir = next(p for p in seed_dir.iterdir() if p.is_dir())
    manifest_path = version_dir / "manifest.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["schema_version"] = 99
    manifest_path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(SchemaVersionMismatchError, match="Schema-Version 99"):
        seed_import(fresh_data_dir, seed_dir)

    # Kein halber Zustand: kein Pointer, keine kopierte Version
    assert read_pointer(fresh_data_dir / "snapshots" / "active.json") is None
    snapshots = fresh_data_dir / "snapshots"
    assert not snapshots.is_dir() or not [
        p for p in snapshots.iterdir() if p.is_dir() and p.name != ".staging"
    ]


def test_cli_seed_import_with_seed_dir(seed_dir, fresh_data_dir, capsys):
    assert main(["seed-import", "--seed-dir", str(seed_dir)]) == 0
    out = capsys.readouterr().out
    assert "importiert und aktiviert" in out
    assert read_pointer(fresh_data_dir / "snapshots" / "active.json") is not None


def test_cli_seed_import_broken_seed_exits_nonzero(seed_dir, fresh_data_dir, capsys):
    version_dir = next(p for p in seed_dir.iterdir() if p.is_dir())
    (version_dir / "squadvector.duckdb").unlink()
    exit_code = main(["seed-import", "--seed-dir", str(seed_dir)])
    assert exit_code != 0
    assert "squadvector.duckdb fehlt" in capsys.readouterr().err
