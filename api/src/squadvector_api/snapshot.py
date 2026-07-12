"""Read-only Zugriff auf den aktiven Snapshot (AD-2).

Die API schreibt den Pointer nie und importiert keinen Pipeline-Code: sie
liest ``active.json`` ueber den core-Helfer, prueft je Request die
Pointer-mtime und bindet das Handle beim Request-Start. Die DuckDB wird je
Request read-only geoeffnet (lokale Datei, deutlich unter dem
2s-Richtwert) — damit gibt es keine geteilten Connections und kein
Drain-Problem beim Pointer-Wechsel. Schema-Mismatch und kaputte Manifeste
sind definierte Zustaende mit deutscher Meldung, nie ein 500er.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from squadvector_core.config import get_data_dir
from squadvector_core.schema import (
    ACTIVE_POINTER_FILENAME,
    SNAPSHOT_DB_FILENAME,
    SNAPSHOTS_DIRNAME,
    ManifestError,
    PointerError,
    SnapshotManifest,
    ensure_supported_schema,
    load_manifest,
    read_pointer,
)

NO_SNAPSHOT_STATUS = "Kein Snapshot aktiv"
ACTIVE_STATUS = "Snapshot aktiv"


@dataclass(frozen=True)
class SnapshotState:
    """Definierter Snapshot-Zustand eines Requests.

    ``snapshot_id`` None deckt zwei Faelle ab: kein Snapshot aktiv oder
    Laden definiert verweigert (Schema-Mismatch, kaputtes Manifest) —
    ``status`` traegt dann die deutsche Klartext-Meldung.
    """

    snapshot_id: str | None
    manifest: SnapshotManifest | None
    db_path: Path | None
    status: str

    @property
    def is_active(self) -> bool:
        return self.snapshot_id is not None

    @property
    def cutoff_utc(self) -> str | None:
        return self.manifest.cutoff_utc if self.manifest else None


_NO_SNAPSHOT = SnapshotState(
    snapshot_id=None, manifest=None, db_path=None, status=NO_SNAPSHOT_STATUS
)

# Cache je Pointer-Datei: (Pfad, mtime_ns) -> Zustand. Aendert die Pipeline
# den Pointer (write-temp-then-rename), aendert sich die mtime und der
# naechste Request bindet die neue Version.
_cache: dict[str, object] = {"key": None, "state": _NO_SNAPSHOT}


def reset_cache() -> None:
    """Nur fuer Tests: erzwingt das Neuladen des Pointers."""
    _cache["key"] = None
    _cache["state"] = _NO_SNAPSHOT


def _load_state(data_dir: Path, pointer_path: Path) -> SnapshotState:
    try:
        version = read_pointer(pointer_path)
    except PointerError as exc:
        return SnapshotState(snapshot_id=None, manifest=None, db_path=None, status=str(exc))
    if version is None:
        return _NO_SNAPSHOT
    snap_dir = data_dir / SNAPSHOTS_DIRNAME / version
    try:
        manifest = load_manifest(snap_dir)
        ensure_supported_schema(manifest)
    except ManifestError as exc:
        return SnapshotState(snapshot_id=None, manifest=None, db_path=None, status=str(exc))
    db_path = snap_dir / SNAPSHOT_DB_FILENAME
    if not db_path.is_file():
        return SnapshotState(
            snapshot_id=None,
            manifest=None,
            db_path=None,
            status=f"Snapshot {version}: {SNAPSHOT_DB_FILENAME} fehlt.",
        )
    return SnapshotState(
        snapshot_id=version, manifest=manifest, db_path=db_path, status=ACTIVE_STATUS
    )


def get_state() -> SnapshotState:
    """Bindet den Snapshot-Zustand fuer genau einen Request (AD-2)."""
    try:
        data_dir = get_data_dir()
    except (ValueError, OSError) as exc:
        return SnapshotState(snapshot_id=None, manifest=None, db_path=None, status=str(exc))
    pointer_path = data_dir / SNAPSHOTS_DIRNAME / ACTIVE_POINTER_FILENAME
    try:
        mtime_ns: int | None = pointer_path.stat().st_mtime_ns
    except FileNotFoundError:
        mtime_ns = None
    except OSError as exc:
        return SnapshotState(snapshot_id=None, manifest=None, db_path=None, status=str(exc))

    key = (str(pointer_path), mtime_ns)
    if _cache["key"] == key:
        return _cache["state"]  # type: ignore[return-value]

    state = _NO_SNAPSHOT if mtime_ns is None else _load_state(data_dir, pointer_path)
    _cache["key"] = key
    _cache["state"] = state
    return state


def open_connection(state: SnapshotState) -> duckdb.DuckDBPyConnection:
    """Oeffnet die Snapshot-DuckDB strikt read-only; Aufrufer schliesst."""
    assert state.db_path is not None
    return duckdb.connect(str(state.db_path), read_only=True)
