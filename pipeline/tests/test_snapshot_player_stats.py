"""Spieler-Match-Statistik-Phase (Story 10.2): Ingest, Zero-vs-NULL, Bruecke.

Netzfrei: die lineups-Antwort kommt als JSON-Fixture ueber den injizierbaren
``fetch_json``-Parameter, no_network sichert das ab.
"""

from datetime import datetime, timezone

import duckdb
import pytest
import yaml
from snapshot_fixtures import PLAYER_STATS_SECTION_YAML

from squadvector_pipeline.inventory.throttle import Throttle
from squadvector_pipeline.snapshot.match_stats import SOFASCORE_API
from squadvector_pipeline.snapshot.player_stats import (
    run_player_stats_step,
    validate_spalten_klassen_config,
)
from squadvector_pipeline.snapshot.zuordnung import EventResolver, Zuordnung

pytestmark = pytest.mark.usefixtures("no_network")

CUTOFF = datetime(2026, 7, 14, 22, 5, tzinfo=timezone.utc)
EVENT_ID = 5001
GAME_ID = 500
LINEUPS_URL = f"{SOFASCORE_API}/event/{EVENT_ID}/lineups"

_SECTIONS = yaml.safe_load(PLAYER_STATS_SECTION_YAML)
POSITIONSGRUPPEN = _SECTIONS["positionsgruppen"]
SPALTEN_KLASSEN = _SECTIONS["spalten_klassen"]
RATING = _SECTIONS["rating"]

SOFASCORE = {
    # Tagesbudget der In-Build-Phase (Story 10.2), getrennt vom Backfill-Budget.
    "lineups": {"request_budget": 50, "throttle_seconds": 1.0},
    "backfill": {
        "request_budget": 50,
        "throttle_seconds": 1.0,
        "abort_on_status": [403, 429],
        "max_fehler_serie": 10,
        "fenster": [],
    },
}
STRIP = {"lineups": ["missingPlayers"]}
TOURNAMENTS = {"L1": 35}


def _player(pid, position, shirt, *, sub=False, stats=None, rating=None):
    player = {
        "player": {"id": pid, "name": f"Spieler {pid}"},
        "position": position,
        "shirtNumber": shirt,
        "substitute": sub,
    }
    block = dict(stats or {})
    if rating is not None:
        block["rating"] = rating
    if block:
        player["statistics"] = block
    return player


def _lineups(home, away, *, missing=None):
    payload = {
        "confirmed": True,
        "home": {"formation": "4-3-3", "players": home},
        "away": {"formation": "4-4-2", "players": away},
    }
    if missing is not None:
        payload["home"]["missingPlayers"] = missing
    return payload


class _Fetcher:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        result = self.responses[url]
        if isinstance(result, Exception):
            raise result
        return result


def _staging_db(tmp_path, *, season=2024, lineup_rows=None, sofascore_map=None):
    """Staging-DB: core.game, core.source_map_player, stats.game_lineup, Queue."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("core", "stats", "meta"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, competition_id VARCHAR, "
            "season BIGINT, date DATE, home_club_id BIGINT, away_club_id BIGINT, "
            "status VARCHAR)"
        )
        con.execute(
            "INSERT INTO core.game VALUES (?, 'L1', ?, DATE '2024-08-24', 27, 15, "
            "'beendet')",
            [GAME_ID, season],
        )
        con.execute(
            "CREATE TABLE core.source_map_player (source VARCHAR, "
            "source_entity_id VARCHAR, canonical_id BIGINT, status VARCHAR, "
            "method VARCHAR, score DOUBLE)"
        )
        for sofascore_id, canonical in (sofascore_map or {}).items():
            con.execute(
                "INSERT INTO core.source_map_player VALUES ('sofascore', ?, ?, "
                "'auto', 'reep', NULL)",
                [sofascore_id, canonical],
            )
        con.execute(
            "CREATE TABLE stats.game_lineup (game_id BIGINT, player_id BIGINT, "
            "club_id BIGINT, heim BOOLEAN, typ VARCHAR, position_label VARCHAR, "
            "nummer BIGINT, kapitaen BOOLEAN, x DOUBLE, y DOUBLE, "
            "angriffsrichtung VARCHAR, quelle VARCHAR)"
        )
        for row in lineup_rows or []:
            con.execute(
                "INSERT INTO stats.game_lineup VALUES (?, ?, NULL, ?, 'startelf', "
                "?, ?, false, NULL, NULL, NULL, 'transfermarkt')",
                row,  # [game_id, player_id, heim, position_label, nummer]
            )
        con.execute(
            "CREATE TABLE meta.mapping_queue (case_id VARCHAR, case_type VARCHAR, "
            "source_pair VARCHAR, source VARCHAR, entity_type VARCHAR, "
            "source_entity_id VARCHAR, source_label VARCHAR, candidate_id BIGINT, "
            "candidate_label VARCHAR, score DOUBLE, method VARCHAR, "
            "fields_json VARCHAR)"
        )
    finally:
        con.close()
    return db_path


def _resolver(data_dir):
    resolver = EventResolver(data_dir)
    resolver.zuordnungen[GAME_ID] = Zuordnung(event_id=EVENT_ID, score=0.99, method="fuzzy")
    return resolver


def _run(db_path, data_dir, fetcher, *, season=2024):
    return run_player_stats_step(
        db_path,
        data_dir,
        positionsgruppen=POSITIONSGRUPPEN,
        spalten_klassen=SPALTEN_KLASSEN,
        rating=RATING,
        tournaments=TOURNAMENTS,
        cutoff=CUTOFF,
        sofascore=SOFASCORE,
        strip_fields=STRIP,
        resolver=_resolver(data_dir),
        fetch_json=fetcher,
        throttle=Throttle(0),
    )


def _rows(db_path, table="stats.player_match_stats"):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(f"SELECT * FROM {table}").pl()
    finally:
        con.close()


def test_zeile_je_spieler_rating_getrennt(tmp_path):
    db_path = _staging_db(
        tmp_path / "db",
        lineup_rows=[[GAME_ID, 10, True, "Attacking Midfield", 42]],
        sofascore_map={"934099": 10},
    )
    fetcher = _Fetcher(
        {
            LINEUPS_URL: _lineups(
                [
                    _player(
                        934099,
                        "M",
                        42,
                        stats={"totalPass": 50, "accuratePass": 44, "goals": 1},
                        rating=7.8,
                    )
                ],
                [],
            )
        }
    )
    summary = _run(db_path, tmp_path / "data", fetcher)
    assert summary["spiele_mit_statistik"] == 1
    stats = _rows(db_path)
    assert stats.height == 1
    zeile = stats.row(0, named=True)
    assert zeile["player_id"] == 10  # kanonische TM-ID, nicht die Sofascore-ID
    assert zeile["sofascore_player_id"] == "934099"
    assert zeile["paesse_gesamt"] == 50 and zeile["paesse_angekommen"] == 44
    assert zeile["tore"] == 1
    assert zeile["quelle"] == "sofascore" and zeile["endpunkt"] == "lineups"
    assert zeile["bruecke_weg"] == "reep+trikotnummer"  # beide Wege einig
    # Positionsgruppe aus grob M + "Attacking Midfield" -> OM.
    assert zeile["positionsgruppe"] == "OM"
    # Rating liegt physisch getrennt.
    rating = _rows(db_path, "stats.player_match_rating_ref")
    assert rating.height == 1
    assert rating.row(0, named=True)["rating"] == pytest.approx(7.8)
    # ... und ist keine Spalte in player_match_stats.
    assert "rating" not in stats.columns


def test_zero_vs_null_je_klasse(tmp_path):
    db_path = _staging_db(
        tmp_path / "db", sofascore_map={"1": 10}
    )
    fetcher = _Fetcher(
        {
            # R1 totalPass fehlt -> 0; R2 minutesPlayed/goalsPrevented fehlen ->
            # NULL; totalTackle vorhanden -> Wert.
            LINEUPS_URL: _lineups(
                [_player(1, "D", 5, stats={"totalTackle": 3})], []
            )
        }
    )
    _run(db_path, tmp_path / "data", fetcher)
    zeile = _rows(db_path).row(0, named=True)
    assert zeile["paesse_gesamt"] == 0  # R1 fehlt -> gemessene 0
    assert zeile["tacklings"] == 3  # R1 vorhanden -> Wert
    assert zeile["minuten_gespielt"] is None  # R2 fehlt -> NULL
    assert zeile["verhinderte_tore"] is None  # R2 fehlt -> NULL


def test_xg_saison_null_und_datenbasis(tmp_path):
    db_path = _staging_db(tmp_path / "db", season=2021, sofascore_map={"1": 10})
    fetcher = _Fetcher(
        {LINEUPS_URL: _lineups([_player(1, "F", 9, stats={"expectedGoals": 0.5})], [])}
    )
    _run(db_path, tmp_path / "data", fetcher, season=2021)
    zeile = _rows(db_path).row(0, named=True)
    # xG-freie Saison: xG-Familie NULL trotz Payload-Wert, Datenbasis ohne-xg.
    assert zeile["xg"] is None and zeile["xa"] is None
    assert zeile["datenbasis"] == "ohne-xg"


def test_r1_vorhanden_aber_unbrauchbar_wird_null_vermieden(tmp_path):
    # R1 (und R3 in xG-Saison) sind IMMER gemessen: ein vorhandener, aber
    # unbrauchbarer Wert (kein Ganzwert, negativ, Fremdtyp, null) wird 0, nie
    # NULL — sonst schleicht sich ein Fremd-NULL an der Disjunktheits-Pruefung
    # vorbei (M1). Nur R2 bleibt bei Schrott NULL.
    db_path = _staging_db(tmp_path / "db", season=2024, sofascore_map={"1": 10})
    fetcher = _Fetcher(
        {
            LINEUPS_URL: _lineups(
                [
                    _player(
                        1,
                        "M",
                        8,
                        stats={
                            "totalPass": "abc",  # R1 Fremdtyp
                            "goals": -1,  # R1 negativ
                            "tacklings": 2.5,  # kein Ganzwert (Schluessel egal)
                            "expectedGoals": None,  # R3 in xG-Saison, null
                            "minutesPlayed": "x",  # R2 Fremdtyp
                        },
                    )
                ],
                [],
            )
        }
    )
    _run(db_path, tmp_path / "data", fetcher)
    zeile = _rows(db_path).row(0, named=True)
    assert zeile["paesse_gesamt"] == 0  # R1 unbrauchbar -> gemessene 0
    assert zeile["tore"] == 0  # R1 negativ -> 0
    assert zeile["xg"] == 0.0  # R3 in xG-Saison, unbrauchbar -> 0
    assert zeile["minuten_gespielt"] is None  # R2 unbrauchbar -> NULL


def test_xg_saison_zero_ohne_schuss(tmp_path):
    db_path = _staging_db(tmp_path / "db", season=2024, sofascore_map={"1": 10})
    # xG-tragende Saison, kein expectedGoals im Payload -> 0 (kein Schuss).
    fetcher = _Fetcher({LINEUPS_URL: _lineups([_player(1, "F", 9, stats={"goals": 0})], [])})
    _run(db_path, tmp_path / "data", fetcher)
    zeile = _rows(db_path).row(0, named=True)
    assert zeile["xg"] == 0.0 and zeile["xa"] == 0.0
    assert zeile["datenbasis"] == "mit-xg"


def test_kurzeinsatz_flag(tmp_path):
    db_path = _staging_db(tmp_path / "db", sofascore_map={"1": 10, "2": 11})
    fetcher = _Fetcher(
        {
            LINEUPS_URL: _lineups(
                [
                    _player(1, "M", 8, stats={"minutesPlayed": 90}),
                    _player(2, "M", 9, sub=True, stats={"minutesPlayed": 8}),
                ],
                [],
            )
        }
    )
    summary = _run(db_path, tmp_path / "data", fetcher)
    assert summary["kurzeinsatz"] == 1
    stats = _rows(db_path).sort("player_id")
    per_pid = {r["player_id"]: r for r in stats.iter_rows(named=True)}
    assert per_pid[10]["unter_rating_minuten"] is False  # 90 Minuten
    assert per_pid[11]["unter_rating_minuten"] is True  # 8 < 20
    assert per_pid[11]["typ"] == "bank"


def test_bruecke_widerspruch_geht_in_queue_und_bleibt_unmatched(tmp_path):
    # reep bildet 934099 -> 10, der Nummern-Join (heim, 42) -> 99: Widerspruch.
    db_path = _staging_db(
        tmp_path / "db",
        lineup_rows=[[GAME_ID, 99, True, "Midfield", 42]],
        sofascore_map={"934099": 10},
    )
    fetcher = _Fetcher({LINEUPS_URL: _lineups([_player(934099, "M", 42)], [])})
    summary = _run(db_path, tmp_path / "data", fetcher)
    assert summary["queue"] == 1 and summary["gemappt"] == 0
    assert _rows(db_path).height == 0  # keine Statistik-Zeile
    queue = _rows(db_path, "meta.mapping_queue")
    assert queue.height == 1
    fall = queue.row(0, named=True)
    assert fall["case_type"] == "spieler_konflikt"
    assert fall["source_entity_id"] == "934099"


def test_kein_schluessel_verwirft_zeile(tmp_path):
    # Kein reep-key, keine Nummer -> Zeile verworfen, keine Statistik.
    db_path = _staging_db(tmp_path / "db")
    fetcher = _Fetcher({LINEUPS_URL: _lineups([_player(1, "M", None)], [])})
    summary = _run(db_path, tmp_path / "data", fetcher)
    assert summary["verworfen"] == 1 and summary["zeilen"] == 0


def test_doppel_mapping_auf_kanonische_id_dedupliziert(tmp_path):
    # Zwei Sofascore-Spieler brueckten auf denselben kanonischen Spieler:
    # (game_id, player_id) muss eindeutig bleiben (DQ-Duplikat-Ziel).
    db_path = _staging_db(tmp_path / "db", sofascore_map={"1": 10, "2": 10})
    fetcher = _Fetcher(
        {LINEUPS_URL: _lineups([_player(1, "M", 8), _player(2, "M", 9)], [])}
    )
    _run(db_path, tmp_path / "data", fetcher)
    stats = _rows(db_path)
    assert stats.height == 1  # keep first, kein Duplikat
    assert stats.row(0, named=True)["player_id"] == 10


def test_missing_players_wird_beim_cache_write_gestrippt(tmp_path):
    data_dir = tmp_path / "data"
    db_path = _staging_db(tmp_path / "db", sofascore_map={"1": 10})
    fetcher = _Fetcher(
        {
            LINEUPS_URL: _lineups(
                [_player(1, "M", 8)],
                [],
                missing=[{"player": {"name": "Verletzt"}, "type": "missing", "reason": 1}],
            )
        }
    )
    _run(db_path, data_dir, fetcher)
    cache = (data_dir / "raw" / "sofascore" / f"lineups_{EVENT_ID}.json").read_text(
        encoding="utf-8"
    )
    assert "missingPlayers" not in cache  # Art. 9 DSGVO: Strip beim Write
    assert "Verletzt" not in cache


def test_spalten_klassen_vollstaendig_und_disjunkt():
    # Der Vertrag deckt exakt die Statistik-Spalten ab (validate raises sonst).
    validate_spalten_klassen_config({"spalten_klassen": SPALTEN_KLASSEN})


def test_spalten_klassen_bricht_bei_spalte_ohne_klasse():
    kaputt = {k: list(v) if isinstance(v, list) else v for k, v in SPALTEN_KLASSEN.items()}
    kaputt["r1_ereigniszaehler"] = [c for c in kaputt["r1_ereigniszaehler"] if c != "tore"]
    from squadvector_pipeline.snapshot import SnapshotError

    with pytest.raises(SnapshotError, match="ohne Klassen-Zuordnung"):
        validate_spalten_klassen_config({"spalten_klassen": kaputt})
