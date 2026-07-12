"""Atomare Pointer-Schreiber und Snapshot-Validierung (AD-2).

``active.json`` und ``example.json`` haben genau einen Schreiber: diese
Pipeline-CLI. Geschrieben wird write-temp-then-rename (os.replace) im
selben Verzeichnis, damit der Wechsel atomar ist und die API nie einen
halben Pointer sieht. Der Lese-Helfer lebt in core (geteilter Kontrakt).
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from squadvector_core.schema import (
    ACTIVE_POINTER_FILENAME,
    EXAMPLE_POINTER_FILENAME,
    MODELS_DIRNAME,
    SNAPSHOT_DB_FILENAME,
    SNAPSHOTS_DIRNAME,
    STAGING_DIRNAME,
    SnapshotManifest,
    ensure_supported_schema,
    load_manifest,
)

from . import SnapshotError

# Snapshot-Versionen: <laufnr>_<datum>; die Laufnr waechst ueber 9999 hinaus
# (mindestens vier Stellen, gerne mehr).
VERSION_PATTERN = re.compile(r"^(\d{4,})_(\d{8})$")


def snapshots_dir(data_dir: Path) -> Path:
    return data_dir / SNAPSHOTS_DIRNAME


def staging_dir(data_dir: Path) -> Path:
    return snapshots_dir(data_dir) / STAGING_DIRNAME


def list_versions(data_dir: Path) -> list[str]:
    """Vorhandene Snapshot-Versionen (Verzeichnisnamen), sortiert."""
    root = snapshots_dir(data_dir)
    if not root.is_dir():
        return []
    return sorted(
        p.name for p in root.iterdir() if p.is_dir() and p.name != STAGING_DIRNAME
    )


def fsync_dir(path: Path) -> None:
    """Crash-Haertung: Verzeichnis-Eintraege (rename/replace) auf Platte zwingen."""
    fd = os.open(path, os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def write_pointer(pointer_path: Path, version: str) -> None:
    """Atomarer Pointer-Wechsel: Temp-Datei im selben Verzeichnis, dann rename."""
    pointer_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = pointer_path.with_name(f".{pointer_path.name}.tmp-{os.getpid()}")
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump({"version": version}, handle)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, pointer_path)
    fsync_dir(pointer_path.parent)


def validate_snapshot(data_dir: Path, version: str) -> SnapshotManifest:
    """Prueft Existenz, Layout, Manifest und Schema-Version eines Snapshots.

    Wirft SnapshotError (bzw. ManifestError aus core) mit deutscher Meldung.
    """
    # Nur echte Versionsnamen zulassen: keine Pfade, kein .staging/..., keine
    # Traversal-Argumente aus der CLI.
    if not VERSION_PATTERN.match(version):
        raise SnapshotError(
            f"Ungueltige Snapshot-Version '{version}': erwartet wird das Muster "
            "<laufnr>_<datum>, z. B. 0001_20260712 (keine Pfade)."
        )
    snap_dir = snapshots_dir(data_dir) / version
    if not snap_dir.is_dir():
        known = ", ".join(list_versions(data_dir)) or "keine"
        raise SnapshotError(
            f"Unbekannte Snapshot-Version '{version}' unter {snapshots_dir(data_dir)}. "
            f"Vorhandene Versionen: {known}."
        )
    manifest = load_manifest(snap_dir)
    ensure_supported_schema(manifest)
    if manifest.snapshot_id != version:
        raise SnapshotError(
            f"Snapshot {version}: Manifest nennt snapshot_id "
            f"'{manifest.snapshot_id}', erwartet '{version}'."
        )
    if not (snap_dir / SNAPSHOT_DB_FILENAME).is_file():
        raise SnapshotError(f"Snapshot {version}: {SNAPSHOT_DB_FILENAME} fehlt.")
    db_files = sorted(
        p.name for p in snap_dir.iterdir() if p.is_file() and p.suffix == ".duckdb"
    )
    if db_files != [SNAPSHOT_DB_FILENAME]:
        raise SnapshotError(
            f"Snapshot {version}: erwartet genau eine .duckdb-Datei "
            f"({SNAPSHOT_DB_FILENAME}), gefunden: {', '.join(db_files)}."
        )
    if not (snap_dir / MODELS_DIRNAME).is_dir():
        raise SnapshotError(f"Snapshot {version}: Ordner {MODELS_DIRNAME}/ fehlt.")
    return manifest


def activate(data_dir: Path, version: str) -> SnapshotManifest:
    """Aktiviert einen Snapshot atomar (letzter Build-Schritt, AD-2).

    Story 1.5 schiebt das DQ-Gate genau zwischen Build und diesen Schritt.
    """
    manifest = validate_snapshot(data_dir, version)
    write_pointer(snapshots_dir(data_dir) / ACTIVE_POINTER_FILENAME, version)
    return manifest


def mark_example(data_dir: Path, version: str) -> SnapshotManifest:
    """Markiert einen Snapshot atomar als Beispiel-Version (example.json)."""
    manifest = validate_snapshot(data_dir, version)
    write_pointer(snapshots_dir(data_dir) / EXAMPLE_POINTER_FILENAME, version)
    return manifest
