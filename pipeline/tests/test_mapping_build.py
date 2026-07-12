"""Build-Integration des Mappings (FR-46, AR-6): Tabellen, Manifest, Rueckkanal."""

import json
from datetime import datetime, timezone

import duckdb
import pytest
from snapshot_fixtures import domain_yaml, seed_mapping_raw

from squadvector_core.userstore import USERSTORE_VERSION, connect_for_api, insert_decision
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.build import build_snapshot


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
    seed_mapping_raw(d)
    store = ReportStore(d)
    now = datetime.now(timezone.utc)
    store.record_run(
        {"run_id": "r1", "source": "clubelo", "status": "ok", "started_at": now, "finished_at": now}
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
    return d


def _open(data_dir, snapshot_id):
    return duckdb.connect(
        str(data_dir / "snapshots" / snapshot_id / "squadvector.duckdb"), read_only=True
    )


def test_build_writes_register_source_maps_and_reports(data_dir):
    result = build_snapshot(data_dir)
    con = _open(data_dir, result.snapshot_id)
    try:
        # 2 Register-Spieler plus 2 Lineup-Nachtraege (Story 2.5: Spieler 20
        # und 21 aus der game_lineups-Fixture, AR-5-Muster).
        assert con.execute("SELECT count(*) FROM core.player").fetchone()[0] == 4
        assert con.execute("SELECT count(*) FROM core.club").fetchone()[0] == 2
        assert con.execute("SELECT count(*) FROM core.game").fetchone()[0] == 1
        # core.competition (Story 2.1): Register-Scope mit kuratierter Sortierung.
        competitions = con.execute(
            "SELECT code, name, country, sort_order FROM core.competition ORDER BY code"
        ).fetchall()
        assert competitions == [
            ("GB1", "Premier League", "England", 1),
            ("L1", "Bundesliga", "Germany", 0),
        ]
        # Erweitertes core.game: Status datenstand-first, Kickoff NULL ohne
        # gemapptes ESPN-Spiel (nie 00:00), Endstand NULL (unbekannt, nie 0).
        game = con.execute(
            "SELECT status, kickoff_utc, home_goals, away_goals, "
            "minute_period, minute, minute_added FROM core.game"
        ).fetchone()
        assert game == ("anstehend", None, None, None, None, None, None)
        club_status = dict(
            con.execute(
                "SELECT status, count(*) FROM core.source_map_club "
                "WHERE source = 'espn' GROUP BY status"
            ).fetchall()
        )
        assert club_status == {"auto": 1, "review": 1}
        # Spiel bleibt unmatched: das review-Team hat keine kanonische ID.
        game_status = con.execute(
            "SELECT status FROM core.source_map_game WHERE source = 'espn'"
        ).fetchone()[0]
        assert game_status == "unmatched"
        # Herkunftstabellen: jede Zeile traegt ihre Quelle.
        assert con.execute(
            "SELECT DISTINCT source FROM stats.source_team"
        ).fetchall() == [("espn",)]
        queue = con.execute(
            "SELECT case_type, count(*) FROM meta.mapping_queue GROUP BY case_type"
        ).fetchall()
        assert dict(queue)["review"] == 1
        params = dict(con.execute("SELECT key, value_json FROM meta.parameters").fetchall())
        assert json.loads(params["mapping"])["fuzzy"]["auto"] == 0.92
        # Anzeige-Sortierung im Snapshot (Story 2.1): Laufzeit liest nur diesen.
        assert json.loads(params["competitions"])["display_order"] == ["L1", "GB1"]
    finally:
        con.close()
    manifest = result.manifest
    assert manifest.mapping is not None
    assert manifest.mapping["register"] == {"player": 2, "club": 2, "game": 1}
    assert manifest.mapping["queue"]["review"] == 1
    assert len(manifest.mapping["raw_files"]) == 6  # 4x TM + 2x reep
    # Transparenz-Zaehler (Review-Befunde): Entscheidungen und Duplikate.
    assert manifest.mapping["decisions_applied"] == 0
    assert manifest.mapping["decisions_orphaned"] == 0
    assert manifest.mapping["duplicates"] == {
        "player": 0,
        "club": 0,
        "game": 0,
        "competition": 0,
    }


def test_rebuild_applies_store_decision_and_removes_case(data_dir):
    first = build_snapshot(data_dir)
    con = _open(data_dir, first.snapshot_id)
    try:
        review_case = con.execute(
            "SELECT source, entity_type, source_entity_id, candidate_id "
            "FROM meta.mapping_queue WHERE case_type = 'review'"
        ).fetchone()
    finally:
        con.close()
    source, entity_type, source_entity_id, candidate_id = review_case

    # Entscheidung wie die API sie speichert (einziger Schreiber).
    store_con = connect_for_api(data_dir)
    insert_decision(
        store_con,
        entity_type=entity_type,
        source=source,
        source_entity_id=source_entity_id,
        action="bestaetigt",
        canonical_id=str(candidate_id),
    )
    store_con.close()

    second = build_snapshot(data_dir)
    con = _open(data_dir, second.snapshot_id)
    try:
        row = con.execute(
            "SELECT status, method, canonical_id FROM core.source_map_club "
            "WHERE source = ? AND source_entity_id = ?",
            [source, source_entity_id],
        ).fetchone()
        assert row == ("manual", "user", candidate_id)
        # Fall erscheint nicht erneut in der Queue (AR-6).
        assert (
            con.execute(
                "SELECT count(*) FROM meta.mapping_queue "
                "WHERE source = ? AND source_entity_id = ?",
                [source, source_entity_id],
            ).fetchone()[0]
            == 0
        )
        # Beide Teams gemappt: das Spiel joint jetzt ueber Datum + Teams.
        game_row = con.execute(
            "SELECT status, canonical_id FROM core.source_map_game WHERE source = 'espn'"
        ).fetchone()
        assert game_row == ("auto", 500)
    finally:
        con.close()
    assert second.manifest.mapping["decisions_applied"] == 1


def test_build_aborts_on_too_new_userstore_with_befund(data_dir):
    con = connect_for_api(data_dir)
    con.execute(f"PRAGMA user_version = {USERSTORE_VERSION + 1}")
    con.close()
    with pytest.raises(SnapshotError, match="Mapping abgebrochen"):
        build_snapshot(data_dir)


def test_build_with_missing_userstore_is_empty_backchannel(data_dir):
    # Keine app.db: definierter leerer Rueckkanal, Build laeuft durch.
    result = build_snapshot(data_dir)
    assert result.manifest.mapping["decisions_applied"] == 0
