"""Match-Statistiken-Build-Schritt (Story 2.3): Parsing, Join, Budget, Cache.

Netzfrei: alle Sofascore-Antworten kommen als JSON-Fixtures ueber den
injizierbaren ``fetch_json``-Parameter, der no_network-Guard sichert das ab
(der echte Abruf laeuft ueber curl_cffi und wird hier nie importiert).
"""

import json
import logging
from datetime import date, datetime, timezone

import duckdb
import pytest

from squadvector_pipeline.inventory.throttle import Throttle
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.match_stats import (
    SOFASCORE_API,
    FetchFehler,
    _TargetGame,
    event_start_timestamp,
    load_teamname_replacements,
    match_event,
    parse_statistics_rows,
    run_match_stats_step,
    validate_match_stats_config,
)

pytestmark = pytest.mark.usefixtures("no_network")

# Anstoss 2026-05-09 13:30 UTC (Bundesliga-Klassiker der API-Fixture).
KICKOFF = datetime(2026, 5, 9, 13, 30, tzinfo=timezone.utc)
START_TS = int(KICKOFF.timestamp())

SEASONS_URL = f"{SOFASCORE_API}/unique-tournament/35/seasons"
EVENTS_URL = f"{SOFASCORE_API}/unique-tournament/35/season/77333/events/round/33"
STATS_URL = f"{SOFASCORE_API}/event/111/statistics"

SEASONS_PAYLOAD = {
    "seasons": [
        {"name": "Bundesliga 26/27", "year": "26/27", "id": 97464},
        {"name": "Bundesliga 25/26", "year": "25/26", "id": 77333},
        {"name": "Bundesliga 24/25", "year": "24/25", "id": 63516},
    ]
}


def _event(event_id=111, start=START_TS, home="FC Bayern München", away="Bayer 04 Leverkusen"):
    return {
        "id": event_id,
        "startTimestamp": start,
        "homeTeam": {"name": home},
        "awayTeam": {"name": away},
        "status": {"code": 100},
    }


EVENTS_PAYLOAD = {"events": [_event()], "hasNextPage": False}


def _item(key, home_value, away_value):
    return {"key": key, "homeValue": home_value, "awayValue": away_value}


def _period(period, items):
    return {"period": period, "groups": [{"groupName": "Match overview", "statisticsItems": items}]}


STATS_PAYLOAD = {
    "statistics": [
        _period(
            "ALL",
            [
                _item("ballPossession", 55, 45),
                _item("totalShotsOnGoal", 14, 17),
                _item("shotsOnGoal", 5, 6),
                _item("cornerKicks", 5, 6),
                _item("fouls", 11, 10),
                _item("expectedGoals", 0.98, 1.37),
                _item("passes", 470, 392),  # fremder Key: wird ignoriert
            ],
        ),
        _period("1ST", [_item("ballPossession", 60, 40), _item("totalShotsOnGoal", 8, 7)]),
        _period("2ND", [_item("ballPossession", 50, 50), _item("totalShotsOnGoal", 6, 10)]),
    ]
}

CONFIG = {
    "request_budget": 40,
    "fuzzy_threshold": 0.80,
    "tournaments": {"L1": 35, "GB1": 17},
}

GAME = [
    1001, "L1", 2025, "33. Matchday", "2026-05-09",
    "FC Bayern München", "Bayer 04 Leverkusen", "2026-05-09 13:30:00",
]


def _staging_db(tmp_path, games):
    """Minimale Staging-DB: core.game mit den vom Schritt gelesenen Spalten."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("core", "stats"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, competition_id VARCHAR, "
            "season BIGINT, round VARCHAR, date DATE, home_club_name VARCHAR, "
            "away_club_name VARCHAR, kickoff_utc TIMESTAMP, status VARCHAR)"
        )
        if games:
            con.executemany(
                "INSERT INTO core.game VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'beendet')",
                games,
            )
    finally:
        con.close()
    return db_path


def _stats_rows(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "SELECT * FROM stats.match_stats ORDER BY game_id, periode"
        ).fetchall()
    finally:
        con.close()


class _Fetcher:
    """Fixture-Fetcher: URL -> Payload oder Exception, zaehlt Aufrufe."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        result = self.responses[url]
        if isinstance(result, Exception):
            raise result
        return result


def _run(db_path, data_dir, fetcher, config=CONFIG, replacements=None):
    return run_match_stats_step(
        db_path,
        data_dir,
        replacements or {},
        config=config,
        fetch_json=fetcher,
        throttle=Throttle(0),
    )


def _happy_fetcher():
    return _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: STATS_PAYLOAD,
        }
    )


def test_statistik_zeilen_fuer_alle_perioden(tmp_path):
    """Voller Durchlauf: Discovery + Statistik ergeben gesamt/1hz/2hz-Zeilen
    mit heim/auswaerts-Paaren, quelle und xg_quelle."""
    db = _staging_db(tmp_path, [GAME])
    fetcher = _happy_fetcher()
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["spiele_mit_statistik"] == 1
    assert summary["zeilen"] == 3
    assert summary["requests"] == 3
    rows = _stats_rows(db)
    assert [(r[0], r[1]) for r in rows] == [(1001, "1hz"), (1001, "2hz"), (1001, "gesamt")]
    gesamt = rows[2]
    # (ballbesitz, schuesse, schuesse_aufs_tor, ecken, fouls, xg) je heim/auswaerts
    assert gesamt[2:14] == (55.0, 45.0, 14, 17, 5, 6, 5, 6, 11, 10, 0.98, 1.37)
    assert (gesamt[14], gesamt[15]) == ("sofascore", "sofascore")
    # Halbzeit ohne xG: xg_quelle bleibt NULL (nie Quellen raten).
    erste = rows[0]
    assert (erste[12], erste[13], erste[14]) == (None, None, None)


def test_fehlende_kategorie_bleibt_null_nie_0(tmp_path):
    """Ecken fehlen beidseitig in der Antwort: Spalten bleiben NULL."""
    payload = {
        "statistics": [
            _period("ALL", [_item("ballPossession", 55, 45), _item("fouls", 3, 4)])
        ]
    }
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher(
        {SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: EVENTS_PAYLOAD, STATS_URL: payload}
    )
    _run(db, tmp_path / "data", fetcher)
    rows = _stats_rows(db)
    assert len(rows) == 1
    gesamt = rows[0]
    assert (gesamt[8], gesamt[9]) == (None, None)  # ecken heim/auswaerts
    assert (gesamt[10], gesamt[11]) == (3, 4)


def test_periode_ohne_werte_bekommt_keine_zeile(tmp_path):
    """Eine Periode ohne eine einzige AC-Kategorie fehlt in der Tabelle."""
    payload = {
        "statistics": [
            _period("ALL", [_item("ballPossession", 55, 45)]),
            _period("2ND", [_item("passes", 200, 180)]),  # nur fremde Keys
        ]
    }
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher(
        {SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: EVENTS_PAYLOAD, STATS_URL: payload}
    )
    _run(db, tmp_path / "data", fetcher)
    assert [r[1] for r in _stats_rows(db)] == ["gesamt"]


def test_zweiter_lauf_nutzt_cache_ohne_requests(tmp_path):
    """Cache-first: der zweite Lauf (neue Staging-DB, gleiches DATA_DIR)
    kommt komplett ohne Netz-Requests aus."""
    data_dir = tmp_path / "data"
    db1 = _staging_db(tmp_path / "lauf1", [GAME])
    _run(db1, data_dir, _happy_fetcher())
    db2 = _staging_db(tmp_path / "lauf2", [GAME])
    fetcher = _Fetcher({})  # jeder Netz-Zugriff waere ein KeyError
    summary = _run(db2, data_dir, fetcher)
    assert fetcher.calls == []
    assert summary["requests"] == 0
    assert summary["cache_treffer"] == 3
    assert summary["zeilen"] == 3


def test_budget_erschoepft_laesst_restspiele_offen(tmp_path, caplog):
    """Budget 2 reicht fuer Discovery, nicht fuer die Statistik: das Spiel
    bleibt fuer den naechsten Lauf, der Build laeuft durch."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    db = _staging_db(tmp_path, [GAME])
    summary = _run(
        db, tmp_path / "data", _happy_fetcher(),
        config={**CONFIG, "request_budget": 2},
    )
    assert summary["requests"] == 2
    assert summary["budget_offen"] == 1
    assert summary["zeilen"] == 0
    assert "bleiben fuer den naechsten Lauf" in caplog.text


def test_budget_zaehlt_nur_netz_requests(tmp_path):
    """Nach einem vollen Lauf traegt auch ein Mini-Budget das Spiel aus dem
    Cache — Gecachtes ist gratis."""
    data_dir = tmp_path / "data"
    _run(_staging_db(tmp_path / "lauf1", [GAME]), data_dir, _happy_fetcher())
    summary = _run(
        _staging_db(tmp_path / "lauf2", [GAME]), data_dir, _Fetcher({}),
        config={**CONFIG, "request_budget": 0},
    )
    assert summary["zeilen"] == 3
    assert summary["requests"] == 0


def test_unzuordenbares_event_bekommt_nie_falsche_game_id(tmp_path, caplog):
    """Namens-Match unter der Schwelle: keine Zeile, Log-Zaehler, und die
    Statistik des fremden Events wird gar nicht erst geholt."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    events = {"events": [_event(home="Werder Bremen", away="1. FC Köln")]}
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher({SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: events})
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["unzuordenbar"] == 1
    assert summary["zeilen"] == 0
    assert STATS_URL not in fetcher.calls
    assert "bleibt ohne Statistik" in caplog.text


def test_http_fehler_ueberspringt_spiel_ohne_abbruch(tmp_path, caplog):
    """403 (z. B. Cloudflare) bei der Statistik: Spiel uebersprungen,
    Logzeile, kein Abbruch."""
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: FetchFehler("HTTP 403", status=403),
        }
    )
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["zeilen"] == 0
    assert "uebersprungen" in caplog.text
    # Der Fehler wird nicht gecacht: der naechste Lauf versucht es erneut.
    assert not (tmp_path / "data" / "raw" / "sofascore" / "statistics_111.json").exists()


def test_kompletter_quell_ausfall_wird_ehrlich_geloggt(tmp_path, caplog):
    """Alle Requests scheitern (Blockade): der Build laeuft durch und der
    Komplett-Ausfall steht im Log."""
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher({SEASONS_URL: FetchFehler("HTTP 403", status=403)})
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["zeilen"] == 0
    assert "nicht nutzbar" in caplog.text


def test_strukturell_abweichende_antwort_degradiert(tmp_path, caplog):
    """Feldnamen passen nicht zum Katalog: Spiel uebersprungen, nichts
    davon landet im Cache."""
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: {"statistik": "voellig anderes Format"},
        }
    )
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["zeilen"] == 0
    assert "strukturell" in caplog.text
    assert not (tmp_path / "data" / "raw" / "sofascore" / "statistics_111.json").exists()


def test_404_ohne_statistik_wird_negativ_gecacht(tmp_path):
    """Event ohne Statistik-Coverage (404): Marker-Datei, der zweite Lauf
    gibt dafuer kein Budget mehr aus."""
    data_dir = tmp_path / "data"
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(_staging_db(tmp_path / "lauf1", [GAME]), data_dir, fetcher)
    assert summary["ohne_statistik"] == 1
    zweiter = _Fetcher({})
    summary2 = _run(_staging_db(tmp_path / "lauf2", [GAME]), data_dir, zweiter)
    assert summary2["ohne_statistik"] == 1
    assert summary2["requests"] == 0
    assert STATS_URL not in zweiter.calls


def test_teamname_replacements_greifen_vor_dem_fuzzy(tmp_path):
    """Sofascore-Schreibweise wird per teamname_replacements.json auf die
    kanonische gehoben, erst dann laeuft rapidfuzz."""
    events = {"events": [_event(home="Bayern Munich", away="Bayer Leverkusen")]}
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher(
        {SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: events, STATS_URL: STATS_PAYLOAD}
    )
    summary = _run(
        db, tmp_path / "data", fetcher,
        replacements={
            "Bayern Munich": "FC Bayern München",
            "Bayer Leverkusen": "Bayer 04 Leverkusen",
        },
    )
    assert summary["spiele_mit_statistik"] == 1


def test_wettbewerb_ohne_turnier_id_wird_uebersprungen(tmp_path, caplog):
    """L2 hat laut Katalog keine Sofascore-EN-Turnier-ID: kein Request."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    game = [2001, "L2", 2025, "33. Matchday", "2026-05-09",
            "Hertha BSC", "FC Schalke 04", "2026-05-09 13:30:00"]
    db = _staging_db(tmp_path, [game])
    fetcher = _Fetcher({})
    summary = _run(db, tmp_path / "data", fetcher)
    assert fetcher.calls == []
    assert summary["zeilen"] == 0
    assert "ohne Sofascore-Turnier-ID" in caplog.text


def test_saison_ausserhalb_der_liste_bleibt_ohne_statistik(tmp_path, caplog):
    """Saison fehlt in der seasons-Antwort: unzuordenbar, nie geraten."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    game = list(GAME)
    game[2] = 1999  # Startjahr ausserhalb der Fixture-Saisons
    db = _staging_db(tmp_path, [game])
    fetcher = _Fetcher({SEASONS_URL: SEASONS_PAYLOAD})
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["unzuordenbar"] == 1
    assert "seasons-Liste" in caplog.text


def test_match_event_datum_muss_passen():
    """Gleiche Namen, anderes Datum: kein Match (nie falsche game_id)."""
    game = _TargetGame(
        game_id=1, competition_id="L1", season=2025, round_number=33,
        date=date(2026, 5, 10), home_name="FC Bayern München",
        away_name="Bayer 04 Leverkusen",
    )
    assert match_event(game, [_event()], 0.8, {}) is None


def test_match_event_berlin_folgetag_zaehlt_als_datums_treffer():
    """Spaeter Anstoss: 22:30 UTC ist in Berlin (CEST) schon der Folgetag —
    das TM-Datum (Berlin-Kalendertag) matcht trotzdem."""
    start = int(datetime(2026, 5, 9, 22, 30, tzinfo=timezone.utc).timestamp())
    game = _TargetGame(
        game_id=1, competition_id="L1", season=2025, round_number=33,
        date=date(2026, 5, 10), home_name="FC Bayern München",
        away_name="Bayer 04 Leverkusen",
    )
    event = match_event(game, [_event(start=start)], 0.8, {})
    assert event is not None and event["id"] == 111


def test_match_event_gleichstand_bleibt_unzugeordnet():
    """Zwei identisch gute Kandidaten: mehrdeutig, kein stiller Zuschlag."""
    game = _TargetGame(
        game_id=1, competition_id="L1", season=2025, round_number=33,
        date=date(2026, 5, 9), home_name="FC Bayern München",
        away_name="Bayer 04 Leverkusen",
    )
    events = [_event(event_id=111), _event(event_id=222)]
    assert match_event(game, events, 0.8, {}) is None


def test_parse_statistics_rows_unfug_werte_bleiben_null():
    """Strings/Bools in homeValue/awayValue werden nie zu Zahlen geraten."""
    payload = {
        "statistics": [
            _period(
                "ALL",
                [
                    {"key": "ballPossession", "homeValue": "55%", "awayValue": True},
                    _item("fouls", 3.5, 4),  # 3.5 ist keine Anzahl -> NULL
                ],
            )
        ]
    }
    rows = parse_statistics_rows(payload, 7)
    assert len(rows) == 1
    row = rows[0]
    assert (row[2], row[3]) == (None, None)  # ballbesitz
    assert (row[10], row[11]) == (None, 4)  # fouls: nur auswaerts zaehlbar


def test_load_teamname_replacements_fehlende_datei_ist_leer(tmp_path):
    assert load_teamname_replacements(tmp_path / "fehlt.json") == {}


def test_load_teamname_replacements_kaputte_datei_bricht_ab(tmp_path):
    path = tmp_path / "teamname_replacements.json"
    path.write_text("{kaputt", encoding="utf-8")
    with pytest.raises(SnapshotError, match="kein gueltiges JSON"):
        load_teamname_replacements(path)
    path.write_text('{"a": 1}', encoding="utf-8")
    with pytest.raises(SnapshotError, match="String -> String"):
        load_teamname_replacements(path)


_TOURNAMENTS = {"L1": 35}


@pytest.mark.parametrize(
    "section, fehler",
    [
        ({}, "Abschnitt 'match_stats'"),
        ({"match_stats": {"request_budget": -1, "fuzzy_threshold": 0.8,
                          "tournaments": _TOURNAMENTS}}, "Ganzzahl >= 0"),
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 1.5,
                          "tournaments": _TOURNAMENTS}}, "zwischen 0 und 1"),
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 0.8,
                          "tournaments": _TOURNAMENTS, "x": 1}}, "unbekannt"),
        # Kuratiertes Turnier-Mapping (Datenparitaet 2026-07-13): Pflicht,
        # nicht leer, positive Ganzzahl-IDs, Codes im Register-Scope.
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 0.8}},
         "tournaments muss ein nicht-leeres Mapping"),
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 0.8,
                          "tournaments": {}}},
         "tournaments muss ein nicht-leeres Mapping"),
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 0.8,
                          "tournaments": {"L1": 0}}}, "positive"),
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 0.8,
                          "tournaments": {"L1": "35"}}}, "positive"),
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 0.8,
                          "tournaments": {5: 35}}}, "kein"),
        # Tippfehler-Schutz: Codes ausserhalb des Register-Scopes.
        ({"match_stats": {"request_budget": 40, "fuzzy_threshold": 0.8,
                          "tournaments": {"XX9": 35}},
          "mapping": {"register": {"competitions": ["L1", "GB1"]}}},
         "ausserhalb von mapping.register.competitions"),
    ],
)
def test_validate_match_stats_config_deutsche_fehler(section, fehler):
    with pytest.raises(SnapshotError, match=fehler):
        validate_match_stats_config(section)


def test_leerer_bestand_kein_request(tmp_path, caplog):
    """Leerer Bestand: der Schritt legt nur die Tabelle an und holt nichts."""
    db = _staging_db(tmp_path, [])
    fetcher = _Fetcher({})
    summary = _run(db, tmp_path / "data", fetcher)
    assert fetcher.calls == []
    assert summary["spiele_kandidaten"] == 0
    assert _stats_rows(db) == []


def _kickoff_utc(db, game_id):
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(
            "SELECT kickoff_utc FROM core.game WHERE game_id = ?", [game_id]
        ).fetchone()[0]
    finally:
        con.close()


def test_spiel_ohne_kickoff_wird_gezielt_und_backfillt(tmp_path):
    """Datenparitaet 2026-07-13: kickoff_utc ist kein Filter mehr — das
    Spiel bekommt Statistik UND die Anstosszeit aus dem startTimestamp
    (UTC) nachgetragen."""
    game = list(GAME)
    game[7] = None  # kickoff_utc NULL
    db = _staging_db(tmp_path, [game])
    summary = _run(db, tmp_path / "data", _happy_fetcher())
    assert summary["spiele_mit_statistik"] == 1
    assert summary["kickoff_backfill"] == 1
    assert _kickoff_utc(db, 1001) == datetime(2026, 5, 9, 13, 30)


def test_backfill_ueberschreibt_nie_vorhandene_kickoffs(tmp_path):
    """ESPN bleibt Primaerquelle: ein Spiel MIT kickoff_utc behaelt seinen
    Wert, auch wenn der Sofascore-startTimestamp abweicht."""
    events = {"events": [_event(start=START_TS + 7200)]}  # 15:30 statt 13:30
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher(
        {SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: events, STATS_URL: STATS_PAYLOAD}
    )
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["spiele_mit_statistik"] == 1
    assert summary["kickoff_backfill"] == 0
    assert _kickoff_utc(db, 1001) == datetime(2026, 5, 9, 13, 30)


def test_backfill_plausibilitaets_guard_gegen_unfug_timestamps(tmp_path):
    """Unfug-startTimestamp (Epoch ausserhalb 1990..2100): das Event faellt
    schon beim Datums-Match durch — kein Match, kein Backfill, kickoff_utc
    bleibt NULL (nie eine geratene Anstosszeit)."""
    game = list(GAME)
    game[7] = None
    events = {"events": [_event(start=2**40)]}  # weit nach 2100
    db = _staging_db(tmp_path, [game])
    fetcher = _Fetcher({SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: events})
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["unzuordenbar"] == 1
    assert summary["kickoff_backfill"] == 0
    assert _kickoff_utc(db, 1001) is None


def test_event_start_timestamp_guard():
    """Backfill-Guard: nur plausible Epoch-Sekunden (1990..2100), nie Bool
    oder Unfug — sonst None."""
    assert event_start_timestamp({"startTimestamp": START_TS}) == START_TS
    assert event_start_timestamp({"startTimestamp": float(START_TS)}) == START_TS
    assert event_start_timestamp({"startTimestamp": True}) is None
    assert event_start_timestamp({"startTimestamp": 2**40}) is None
    assert event_start_timestamp({"startTimestamp": -5}) is None
    assert event_start_timestamp({"startTimestamp": "bald"}) is None
    assert event_start_timestamp({}) is None


GB_SEASONS_URL = f"{SOFASCORE_API}/unique-tournament/17/seasons"
GB_EVENTS_URL = f"{SOFASCORE_API}/unique-tournament/17/season/88888/events/round/38"
GB_STATS_URL = f"{SOFASCORE_API}/event/222/statistics"


def test_multi_tournament_discovery_iteriert_alle_ligen(tmp_path):
    """Zwei Ligen im Bestand: die Discovery laeuft je konfiguriertem
    Turnier (eigene seasons/events-Abrufe), juengste Spiele zuerst — das
    Premier-League-Spiel vom 24.05. loest die ersten Requests aus."""
    gb_start = int(datetime(2026, 5, 24, 15, 0, tzinfo=timezone.utc).timestamp())
    gb_game = [
        3001, "GB1", 2025, "38. Matchday", "2026-05-24",
        "Arsenal FC", "Chelsea FC", None,
    ]
    db = _staging_db(tmp_path, [GAME, gb_game])
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: STATS_PAYLOAD,
            GB_SEASONS_URL: {
                "seasons": [
                    {"name": "Premier League 25/26", "year": "25/26", "id": 88888}
                ]
            },
            GB_EVENTS_URL: {
                "events": [
                    _event(event_id=222, start=gb_start,
                           home="Arsenal FC", away="Chelsea FC")
                ]
            },
            GB_STATS_URL: STATS_PAYLOAD,
        }
    )
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["spiele_mit_statistik"] == 2
    assert summary["kickoff_backfill"] == 1  # nur das GB1-Spiel ohne kickoff
    assert fetcher.calls[0] == GB_SEASONS_URL  # juengstes Spiel zuerst
    assert _kickoff_utc(db, 3001) == datetime(2026, 5, 24, 15, 0)


def test_cache_dateien_sind_rohes_json(tmp_path):
    """Der Cache traegt die rohen Antworten (atomar geschrieben), keine
    Wrapper — Katalog-Konvention DATA_DIR/raw/sofascore/."""
    data_dir = tmp_path / "data"
    _run(_staging_db(tmp_path, [GAME]), data_dir, _happy_fetcher())
    raw = data_dir / "raw" / "sofascore"
    assert json.loads((raw / "seasons_35.json").read_text(encoding="utf-8")) == SEASONS_PAYLOAD
    assert json.loads((raw / "statistics_111.json").read_text(encoding="utf-8")) == STATS_PAYLOAD
    assert not list(raw.glob("*.part"))
