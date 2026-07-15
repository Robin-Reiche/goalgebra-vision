"""Schema-Versions-Kontrakt und Snapshot-Manifest (AD-2).

Geteilter Kontrakt zwischen Pipeline und API: die Pipeline schreibt
``SNAPSHOT_SCHEMA_VERSION`` ins Manifest, API und Aktivierung verweigern
bei Mismatch mit definiertem Fehlerzustand und deutscher Meldung.
Pointer-Dateien (``active.json``, ``example.json``) tragen
``{"version": "<snapshot_id>"}``; der Lese-Helfer lebt hier, die
Schreib-Helfer leben ausschliesslich in der Pipeline (einziger Schreiber).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

# Aktuelle Schema-Version, die die Pipeline in neue Snapshots schreibt. Story
# 10.2 hebt sie von 1 auf 2 (neue Tabellen stats.player_match_stats,
# stats.player_match_rating_ref, ml-Feature-Views). Story 10.3 hebt sie auf 3
# (neue Tabellen stats.game_shot, stats.momentum_calibration; additive Spalten
# stats.game_event.tor_art, stats.game_momentum.datenbasis). Story 10.4 hebt sie
# auf 4 (neue Tabelle stats.match_stats_kategorie mit den vollen Team-Kategorien;
# additive meta.parameters statistik_kategorien und bild_templates).
SNAPSHOT_SCHEMA_VERSION = 4

# Aelteste noch bediente Schema-Version. Ein Snapshot in
# [MIN_SUPPORTED_SCHEMA_VERSION, SNAPSHOT_SCHEMA_VERSION] gilt als kompatibel:
# die neuen Tabellen fehlen dort zwar, aber die API liefert dafuer eine
# typisierte Absenz (not_covered) statt eines 500ers oder einer 0 (AR-11).
# Erst eine Version DARUNTER wird definiert verweigert (deutscher Klartext).
# So bleibt der Story-2.6-Beispiel-Snapshot (Version 1) bedienbar, bis ein
# Build ihn neu erzeugt.
MIN_SUPPORTED_SCHEMA_VERSION = 1

# Snapshot-Layout (AD-2): data/snapshots/<laufnr>_<datum>/ mit genau einer
# DuckDB, models/-Ordner und manifest.json; Pointer liegen daneben.
SNAPSHOTS_DIRNAME = "snapshots"
STAGING_DIRNAME = ".staging"
ACTIVE_POINTER_FILENAME = "active.json"
EXAMPLE_POINTER_FILENAME = "example.json"
MANIFEST_FILENAME = "manifest.json"
SNAPSHOT_DB_FILENAME = "squadvector.duckdb"
MODELS_DIRNAME = "models"


class ManifestError(ValueError):
    """Manifest fehlt, ist unlesbar oder verletzt den Pflichtfeld-Kontrakt."""


class SchemaVersionMismatchError(ManifestError):
    """Snapshot-Schema-Version passt nicht zur unterstuetzten Version."""


class PointerError(ValueError):
    """Pointer-Datei (active.json/example.json) ist unlesbar oder ungueltig."""


@dataclass(frozen=True)
class SnapshotManifest:
    """Pflichtfelder des Snapshot-Manifests (AD-2).

    ``cutoff_utc`` ist der globale Snapshot-Stichtag (Build-Start UTC,
    ISO-8601) und die einzige Uhr; die Stichtage je Quelle in ``sources``
    sind reiner Datenstands-Ausweis.
    """

    snapshot_id: str
    schema_version: int
    cutoff_utc: str
    sources: list[dict[str, Any]]
    coverage: dict[str, Any]
    parameters: dict[str, Any]
    # DQ-Zusammenfassung (FR-48): Gate-Entscheid, Befund-Zaehler je
    # Schweregrad und Pruefumfang. Optional, damit Snapshots von vor
    # Story 1.5 (Seed-Kopie) ohne Schema-Bump gueltig bleiben.
    dq: dict[str, Any] | None = None
    # Mapping-Zusammenfassung (FR-46): Zaehler je Quellenpaar, Queue-Umfang,
    # eingefrorene Roh-Datei-Staende. Optional aus demselben Grund wie dq.
    mapping: dict[str, Any] | None = None


def _require(data: dict[str, Any], key: str, origin: str) -> Any:
    if key not in data:
        raise ManifestError(f"Manifest {origin}: Pflichtfeld '{key}' fehlt.")
    return data[key]


def _ensure_utc_iso(value: Any, *, field: str, origin: str) -> None:
    """Prueft einen Stichtag auf ISO-8601 in UTC (Offset +00:00)."""
    if not isinstance(value, str):
        raise ManifestError(
            f"Manifest {origin}: '{field}' muss ein ISO-8601-String in UTC sein."
        )
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ManifestError(
            f"Manifest {origin}: '{field}' ({value!r}) ist kein gueltiger "
            "ISO-8601-Zeitstempel."
        ) from exc
    if parsed.utcoffset() is None or parsed.utcoffset().total_seconds() != 0:
        raise ManifestError(
            f"Manifest {origin}: '{field}' ({value!r}) muss in UTC "
            "angegeben sein (Offset +00:00)."
        )


def parse_manifest(data: Any, *, origin: str = "") -> SnapshotManifest:
    """Validiert ein Manifest-Dict gegen den Pflichtfeld-Kontrakt.

    Wirft ManifestError mit deutscher Klartext-Meldung; ``origin`` benennt
    die Herkunft (Pfad) fuer die Meldung.
    """
    if not isinstance(data, dict):
        raise ManifestError(f"Manifest {origin}: erwartet ein JSON-Objekt.")

    snapshot_id = _require(data, "snapshot_id", origin)
    if not isinstance(snapshot_id, str) or not snapshot_id.strip():
        raise ManifestError(f"Manifest {origin}: 'snapshot_id' muss ein nicht-leerer String sein.")

    schema_version = _require(data, "schema_version", origin)
    if not isinstance(schema_version, int) or isinstance(schema_version, bool):
        raise ManifestError(f"Manifest {origin}: 'schema_version' muss eine Ganzzahl sein.")

    cutoff_utc = _require(data, "cutoff_utc", origin)
    _ensure_utc_iso(cutoff_utc, field="cutoff_utc", origin=origin)

    sources = _require(data, "sources", origin)
    if not isinstance(sources, list):
        raise ManifestError(f"Manifest {origin}: 'sources' muss eine Liste sein.")
    for entry in sources:
        if not isinstance(entry, dict) or not isinstance(entry.get("source"), str):
            raise ManifestError(
                f"Manifest {origin}: jeder 'sources'-Eintrag braucht ein "
                "String-Feld 'source'."
            )
        if "cutoff_utc" not in entry:
            raise ManifestError(
                f"Manifest {origin}: Quelle '{entry['source']}' ohne Feld "
                "'cutoff_utc' (Stichtag je Quelle, null erlaubt)."
            )
        # Stichtag je Quelle: dieselbe UTC-Pruefung wie der globale, None
        # bleibt erlaubt (Quelle ohne bekannten Datenstand).
        if entry["cutoff_utc"] is not None:
            _ensure_utc_iso(
                entry["cutoff_utc"],
                field=f"sources[{entry['source']}].cutoff_utc",
                origin=origin,
            )

    coverage = _require(data, "coverage", origin)
    if not isinstance(coverage, dict):
        raise ManifestError(f"Manifest {origin}: 'coverage' muss ein Objekt sein.")

    parameters = _require(data, "parameters", origin)
    if not isinstance(parameters, dict):
        raise ManifestError(f"Manifest {origin}: 'parameters' muss ein Objekt sein.")

    dq = data.get("dq")
    if dq is not None and not isinstance(dq, dict):
        raise ManifestError(f"Manifest {origin}: 'dq' muss ein Objekt sein.")

    mapping = data.get("mapping")
    if mapping is not None and not isinstance(mapping, dict):
        raise ManifestError(f"Manifest {origin}: 'mapping' muss ein Objekt sein.")

    return SnapshotManifest(
        snapshot_id=snapshot_id,
        schema_version=schema_version,
        cutoff_utc=cutoff_utc,
        sources=sources,
        coverage=coverage,
        parameters=parameters,
        dq=dq,
        mapping=mapping,
    )


def load_manifest(snapshot_dir: Path) -> SnapshotManifest:
    """Liest und validiert ``manifest.json`` eines Snapshot-Verzeichnisses."""
    path = snapshot_dir / MANIFEST_FILENAME
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise ManifestError(
            f"Snapshot {snapshot_dir.name}: {MANIFEST_FILENAME} fehlt unter {snapshot_dir}."
        ) from exc
    except OSError as exc:
        raise ManifestError(
            f"Snapshot {snapshot_dir.name}: {MANIFEST_FILENAME} ist nicht lesbar: {exc}"
        ) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ManifestError(
            f"Snapshot {snapshot_dir.name}: {MANIFEST_FILENAME} ist kein gueltiges JSON: {exc}"
        ) from exc
    return parse_manifest(data, origin=str(path))


def ensure_supported_schema(manifest: SnapshotManifest) -> None:
    """Verweigert definiert bei Schema-Mismatch (AD-2, geteilte Meldung).

    Kompatibel ist jede Version im Bereich [MIN_SUPPORTED_SCHEMA_VERSION,
    SNAPSHOT_SCHEMA_VERSION]: einem Snapshot ohne die neuen Tabellen fehlen
    dort nur Zeilen, die API liefert dafuer eine typisierte Absenz statt
    eines Fehlers (AR-11). Ausserhalb des Bereichs wird definiert verweigert.
    Die Handlungsanleitung haengt an der Richtung: ein zu alter Snapshot
    laesst sich neu bauen, ein zu neuer braucht eine neuere App-Version.
    """
    if MIN_SUPPORTED_SCHEMA_VERSION <= manifest.schema_version <= SNAPSHOT_SCHEMA_VERSION:
        return
    if manifest.schema_version < MIN_SUPPORTED_SCHEMA_VERSION:
        hinweis = (
            "Der Snapshot ist aelter als diese App-Version: bitte neu bauen "
            "(squadvector-pipeline build)."
        )
    else:
        hinweis = (
            "Der Snapshot ist neuer als diese App-Version: bitte die "
            "App-Version aktualisieren."
        )
    raise SchemaVersionMismatchError(
        f"Snapshot {manifest.snapshot_id} hat Schema-Version "
        f"{manifest.schema_version}, diese App-Version erwartet "
        f"{SNAPSHOT_SCHEMA_VERSION}. {hinweis}"
    )


def read_pointer(pointer_path: Path) -> str | None:
    """Liest eine Pointer-Datei; None, wenn sie nicht existiert.

    Wirft PointerError mit deutscher Meldung, wenn die Datei unlesbar ist
    oder kein ``{"version": "<snapshot_id>"}`` traegt.
    """
    try:
        raw = pointer_path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise PointerError(f"Pointer-Datei {pointer_path} ist nicht lesbar: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise PointerError(
            f"Pointer-Datei {pointer_path} ist kein gueltiges JSON: {exc}"
        ) from exc
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version.strip():
        raise PointerError(
            f"Pointer-Datei {pointer_path} traegt kein Feld 'version' mit Snapshot-ID."
        )
    return version
