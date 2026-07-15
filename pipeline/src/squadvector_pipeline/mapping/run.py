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
from .engine import SOURCE_ESPN, map_reep_sofascore_players, run_engine
from .ingest import enrich_games, run_ingest, write_register_tables
from .report import append_source_map_rows, build_outputs, write_mapping_tables

log = logging.getLogger("squadvector.mapping")


def run_mapping_step(
    db_path: Path,
    data_dir: Path,
    mapping_config: dict[str, Any],
    *,
    snapshot_id: str,
    cutoff_utc: str,
    display_order: list[str],
    display_names: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Fuehrt Ingest + Mapping gegen die Staging-DB aus, liefert die Summary.

    ``display_order`` ist die kuratierte Wettbewerbs-Sortierung aus
    configs/domain.yaml (competitions.display_order) fuer core.competition,
    ``display_names`` sind die optionalen Namens-Overrides daneben.
    """
    ingest = run_ingest(data_dir, mapping_config, display_order, display_names)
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
    # Spiel-Anreicherung (Story 2.1): kanonisch gemappte ESPN-Spiele liefern
    # Kickoff/Status/Minute/Score, TM-Endstaende bleiben die historische Basis.
    # Kollisionen (zwei ESPN-Events auf derselben canonical_id) gewinnen nie
    # still: der erste Eintrag bleibt deterministisch stehen, der Rest wird
    # geloggt.
    espn_game_ids: dict[int, str] = {}
    for entry in entries.games:
        if entry.source != SOURCE_ESPN or entry.canonical_id is None:
            continue
        if entry.canonical_id in espn_game_ids:
            log.warning(
                "Mapping: ESPN-Event %s kollidiert auf canonical_id %s "
                "(bereits %s) — Erst-Eintrag bleibt.",
                entry.source_entity_id,
                entry.canonical_id,
                espn_game_ids[entry.canonical_id],
            )
            continue
        espn_game_ids[entry.canonical_id] = entry.source_entity_id
    ingest.games = enrich_games(ingest.games, ingest.espn_games, espn_game_ids)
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
    # Sofascore-Spieler-Bruecke (Story 10.2, Weg 1): reep bildet key_sofascore
    # auf das kanonische Register ab. Als zusaetzliche Quelle an
    # core.source_map_player angehaengt (INSERT ohne CREATE) — die
    # Spieler-Statistik-Phase liest sie von dort. Nicht ueber die entries-Map,
    # damit sie die reep/espn-Report-Zeilen nicht mit einer dritten Quelle
    # vermischt.
    sofascore_player_entries = map_reep_sofascore_players(
        ingest.reep_players,
        {int(pid) for pid in ingest.players.get_column("player_id").to_list()}
        if ingest.players.height
        else set(),
        decisions,
        entries.decision_stats,
    )
    try:
        write_register_tables(con, ingest)
        write_mapping_tables(con, entries, outputs)
        sofascore_rows = [
            [e.source, e.source_entity_id, e.canonical_id, e.status, e.method, e.score]
            for e in sofascore_player_entries
        ]
        append_source_map_rows(con, "player", sofascore_rows)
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
    # Anteil der Sofascore-Spieler-Bruecke (Weg 1) im Mapping-Report (Story 10.2).
    summary["sofascore_player_bridge"] = len(sofascore_player_entries)
    summary["duplicates"] = dict(ingest.duplicates)
    summary["raw_files"] = [info.as_dict() for info in ingest.raw_files]
    return summary
