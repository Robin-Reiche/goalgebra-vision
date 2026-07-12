"""Orchestrierung des Mapping-Schritts im Snapshot-Build (vor dem DQ-Gate).

Reihenfolge: Ingest (cache-first Downloads, ESPN aus dem Cache), Nutzer-
Store read-only lesen (Rueckkanal, AR-6), Engine (Store > reep > Fuzzy),
Report/Stichprobe/Queue, alles in die Staging-DuckDB schreiben. Liefert
die Manifest-Zusammenfassung inklusive der eingefrorenen Roh-Datei-Staende.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import duckdb

from squadvector_core.userstore import UserStoreError, read_latest_decisions

from ..snapshot import SnapshotError
from .engine import run_engine
from .ingest import run_ingest, write_register_tables
from .report import build_outputs, write_mapping_tables

log = logging.getLogger("squadvector.mapping")


def run_mapping_step(
    db_path: Path,
    data_dir: Path,
    mapping_config: dict[str, Any],
    *,
    snapshot_id: str,
    cutoff_utc: str,
) -> dict[str, Any]:
    """Fuehrt Ingest + Mapping gegen die Staging-DB aus, liefert die Summary."""
    ingest = run_ingest(data_dir, mapping_config)
    try:
        decisions = read_latest_decisions(data_dir)
    except UserStoreError as exc:
        # Unbekannte user_version oder unlesbarer Store: Befund, kein Traceback.
        raise SnapshotError(f"Mapping abgebrochen: {exc}") from exc
    if decisions:
        log.info(
            "Mapping: %d Nutzer-Entscheidung(en) aus dem Store (Rueckkanal)",
            len(decisions),
        )

    entries = run_engine(
        register_players=ingest.players,
        register_clubs=ingest.clubs,
        register_games=ingest.games,
        reep_players=ingest.reep_players,
        reep_teams=ingest.reep_teams,
        espn_teams=ingest.espn_teams,
        espn_games=ingest.espn_games,
        decisions=decisions,
        mapping_config=mapping_config,
    )
    outputs = build_outputs(
        entries,
        ingest,
        snapshot_id=snapshot_id,
        cutoff_utc=cutoff_utc,
        sample_size=int(mapping_config["audit_sample_size"]),
    )

    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Mapping: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        write_register_tables(con, ingest)
        write_mapping_tables(con, entries, outputs)
    except duckdb.Error as exc:
        raise SnapshotError(f"Mapping-Tabellen lassen sich nicht schreiben: {exc}") from exc
    finally:
        con.close()

    summary = outputs.manifest_summary()
    summary["register"] = {
        "player": ingest.players.height,
        "club": ingest.clubs.height,
        "game": ingest.games.height,
    }
    # Zaehler aus der Engine: angewendete vs. verwaiste Entscheidungen
    # (Ziel-ID nicht mehr im Register) plus Ingest-Duplikate je Tabelle.
    summary["decisions_applied"] = entries.decision_stats.applied
    summary["decisions_orphaned"] = entries.decision_stats.orphaned
    summary["duplicates"] = dict(ingest.duplicates)
    summary["raw_files"] = [info.as_dict() for info in ingest.raw_files]
    return summary
