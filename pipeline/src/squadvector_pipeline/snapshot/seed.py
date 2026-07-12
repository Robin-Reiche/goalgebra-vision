"""Seed-Import (AD-2, FR-45): Repo-Kopie des Beispiel-Snapshots uebernehmen.

Gate ist der Schema- und Manifest-Check (kein DQ-Lauf). Kopiert wird nach
``data/snapshots/.staging/`` und per rename sichtbar gemacht, die
Aktivierung ist atomar durch die Pipeline — kein halber Zustand, die
Seed-Kopie selbst wird nie Lese-Quelle zur Laufzeit.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from squadvector_core.schema import (
    MANIFEST_FILENAME,
    MODELS_DIRNAME,
    SNAPSHOT_DB_FILENAME,
    ManifestError,
    ensure_supported_schema,
    load_manifest,
)

from . import SnapshotError
from .activate import (
    VERSION_PATTERN,
    activate,
    fsync_dir,
    snapshots_dir,
    staging_dir,
    validate_snapshot,
)
from ..jobs import pipeline_lock


def default_seed_dir() -> Path:
    """seed/ im Repo-Root; SEED_DIR aus der Umgebung uebersteuert (Tests)."""
    raw = os.environ.get("SEED_DIR", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    # pipeline/src/squadvector_pipeline/snapshot/seed.py -> Repo-Root ist parents[4]
    return Path(__file__).resolve().parents[4] / "seed"


def find_seed_snapshot(seed_dir: Path) -> Path | None:
    """Juengster Snapshot-Kandidat in seed/: Verzeichnisname im
    Versions-Muster <laufnr>_<datum> plus manifest.json."""
    if not seed_dir.is_dir():
        return None
    candidates = sorted(
        p
        for p in seed_dir.iterdir()
        if p.is_dir() and VERSION_PATTERN.match(p.name) and (p / MANIFEST_FILENAME).is_file()
    )
    return candidates[-1] if candidates else None


def seed_import(data_dir: Path, seed_dir: Path) -> str:
    """Importiert den Beispiel-Snapshot aus seed/ und aktiviert ihn atomar."""
    source_dir = find_seed_snapshot(seed_dir)
    if source_dir is None:
        raise SnapshotError(
            f"Kein Beispiel-Snapshot unter {seed_dir} gefunden (erwartet ein "
            f"Versions-Verzeichnis mit {MANIFEST_FILENAME}). Alternativ selbst "
            "bauen: squadvector-pipeline build"
        )

    # Gate: Schema- und Manifest-Check statt DQ-Lauf, vollstaendig VOR der
    # Kopie. models/ darf ein .gitkeep tragen (Git-Trackbarkeit des leeren
    # Ordners im Repo), das wird toleriert und mitkopiert.
    manifest = load_manifest(source_dir)
    ensure_supported_schema(manifest)
    if manifest.snapshot_id != source_dir.name:
        raise SnapshotError(
            f"Seed-Snapshot {source_dir.name}: Manifest nennt snapshot_id "
            f"'{manifest.snapshot_id}', erwartet '{source_dir.name}'."
        )
    if not (source_dir / SNAPSHOT_DB_FILENAME).is_file():
        raise SnapshotError(f"Seed-Snapshot {source_dir.name}: {SNAPSHOT_DB_FILENAME} fehlt.")
    if not (source_dir / MODELS_DIRNAME).is_dir():
        raise SnapshotError(f"Seed-Snapshot {source_dir.name}: Ordner {MODELS_DIRNAME}/ fehlt.")

    version = manifest.snapshot_id
    with pipeline_lock(data_dir, owner=f"cli:seed-import:{os.getpid()}"):
        target_dir = snapshots_dir(data_dir) / version
        if target_dir.is_dir():
            # Idempotenter Import: vorhandene Kopie validieren; ist sie
            # ungueltig (halber Kopiervorgang, kaputtes Manifest), wird sie
            # durch eine frische Kopie ersetzt.
            try:
                validate_snapshot(data_dir, version)
            except (SnapshotError, ManifestError):
                shutil.rmtree(target_dir)
        if not target_dir.is_dir():
            copy_dir = staging_dir(data_dir) / version
            if copy_dir.exists():
                shutil.rmtree(copy_dir)
            copy_dir.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(source_dir, copy_dir)
            copy_dir.rename(target_dir)  # gleicher FS: atomar sichtbar
            fsync_dir(target_dir.parent)  # Crash-Haertung: rename auf Platte zwingen

        activate(data_dir, version)
    return version
