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
from squadvector_pipeline.snapshot.cache_sweep import sweep_cache
from squadvector_pipeline.snapshot.match_stats import (
    SOFASCORE_API,
    FetchFehler,
    SofascoreClient,
    _TargetGame,
    event_start_timestamp,
    load_teamname_replacements,
    match_event,
    parse_statistics_rows,
    parse_statistik_kategorie_rows,
    run_match_stats_step,
    validate_bild_templates_config,
    validate_match_stats_config,
    validate_statistik_kategorien_config,
)
from squadvector_pipeline.snapshot.zuordnung import EventResolver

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


def _run(
    db_path,
    data_dir,
    fetcher,
    config=CONFIG,
    replacements=None,
    sofascore=None,
    strip_fields=None,
    resolver=None,
):
    return run_match_stats_step(
        db_path,
        data_dir,
        replacements or {},
        config=config,
        sofascore=sofascore,
        strip_fields=strip_fields,
        resolver=resolver,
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


def test_403_stoppt_die_phase_sofort_ohne_weiteren_request(tmp_path, caplog):
    """Story 10.1, zweistufiger Fehlerpfad: 403 ist eine Sperre, keine
    Degradation. Die Phase stoppt sofort, das zweite Spiel loest keinen
    Request mehr aus, die Bilanz steht im Log und im Summary — der Build
    laeuft trotzdem weiter (kein Abbruch)."""
    gb_game = [3001, "GB1", 2025, "38. Matchday", "2026-05-24",
               "Arsenal FC", "Chelsea FC", None]
    db = _staging_db(tmp_path, [GAME, gb_game])
    fetcher = _Fetcher(
        {
            GB_SEASONS_URL: {
                "seasons": [{"name": "PL 25/26", "year": "25/26", "id": 88888}]
            },
            GB_EVENTS_URL: FetchFehler("HTTP 403", status=403),
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: STATS_PAYLOAD,
        }
    )
    summary = _run(db, tmp_path / "data", fetcher)
    # Nach der Sperre kein einziger weiterer Abruf — auch nicht fuer das
    # Bundesliga-Spiel, das ohne Sperre drangekommen waere.
    assert fetcher.calls == [GB_SEASONS_URL, GB_EVENTS_URL]
    assert summary["zeilen"] == 0
    sperre = summary["sperre"]
    assert sperre["quelle"] == "sofascore"
    assert sperre["status"] == 403
    assert sperre["endpunkt"] == "events"
    assert sperre["erfolgreiche_requests"] == 1
    assert sperre["letztes_spiel"] is None
    assert "gesperrt" in caplog.text
    # Der Fehler wird nicht gecacht: der naechste Lauf versucht es erneut.
    assert not (tmp_path / "data" / "raw" / "sofascore" / "statistics_111.json").exists()


def test_429_stoppt_die_phase_wie_403(tmp_path):
    """Rate-Limit ist dieselbe Sperre: kein Retry, keine Drossel-Absenkung."""
    db = _staging_db(tmp_path, [GAME])
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: FetchFehler("HTTP 429", status=429),
        }
    )
    summary = _run(db, tmp_path / "data", fetcher)
    assert summary["sperre"]["status"] == 429
    assert summary["zeilen"] == 0


def test_fehler_serie_ohne_erfolg_gilt_als_sperre(tmp_path, caplog):
    """Eine Quelle, die mit 503 blockt, verbrennt nicht das volle Budget:
    nach max_fehler_serie Fehlern hintereinander ohne einen Erfolg stoppt die
    Phase, obwohl 503 kein Sperr-Statuscode ist."""
    spiele = [
        [4000 + i, "L1", 2025, "33. Matchday", "2026-05-09",
         f"Heimverein {i}", f"Gastverein {i}", None]
        for i in range(4)
    ]
    events = {
        "events": [
            _event(event_id=500 + i, home=f"Heimverein {i}", away=f"Gastverein {i}")
            for i in range(4)
        ]
    }
    db = _staging_db(tmp_path, spiele)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: events,
            **{
                f"{SOFASCORE_API}/event/{500 + i}/statistics": FetchFehler(
                    "HTTP 503", status=503
                )
                for i in range(4)
            },
        }
    )
    summary = _run(
        db,
        tmp_path / "data",
        fetcher,
        sofascore={"backfill": {"abort_on_status": [403, 429], "max_fehler_serie": 2}},
    )
    # Discovery (2) plus zwei fehlgeschlagene Statistik-Abrufe, dann Stopp —
    # die beiden restlichen Spiele kosten kein Budget mehr.
    assert len(fetcher.calls) == 4
    assert summary["sperre"]["status"] is None
    assert summary["sperre"]["endpunkt"] == "statistics"
    assert summary["sperre"]["erfolgreiche_requests"] == 2
    assert "blockt in Serie" in caplog.text


def test_erfolg_setzt_die_fehler_serie_zurueck(tmp_path):
    """Ein Erfolg zwischen zwei Fehlern ist keine Serie: der Lauf geht weiter."""
    gb_game = [3001, "GB1", 2025, "38. Matchday", "2026-05-24",
               "Arsenal FC", "Chelsea FC", None]
    db = _staging_db(tmp_path, [GAME, gb_game])
    fetcher = _Fetcher(
        {
            # Juengstes Spiel zuerst (GB1): Fehler, dann L1 erfolgreich.
            GB_SEASONS_URL: FetchFehler("HTTP 503", status=503),
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            STATS_URL: STATS_PAYLOAD,
        }
    )
    summary = _run(
        db,
        tmp_path / "data",
        fetcher,
        sofascore={"backfill": {"abort_on_status": [403, 429], "max_fehler_serie": 2}},
    )
    assert summary["sperre"] is None
    assert summary["spiele_mit_statistik"] == 1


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


def test_error_payload_200_wird_wie_404_negativ_gecacht(tmp_path):
    """H2: HTTP 200 mit {'error': ...} (Sofascore fuer Events ohne Coverage, z. B.
    lineups) ist KEIN Struktur-Fehler: Negativ-Marker, Status kein_inhalt, die
    Fehler-Serie bleibt und der Folge-Lauf holt nichts mehr (kein Budget-Leck,
    keine falsche Sperre)."""
    data_dir = tmp_path / "data"
    url = f"{SOFASCORE_API}/event/111/lineups"
    summary = {"requests": 0, "cache_treffer": 0, "uebersprungen_404": 0}
    fetcher = _Fetcher({url: {"error": {"code": 404, "message": "Not found"}}})
    client = SofascoreClient(data_dir, 10, fetcher, Throttle(0), summary)
    payload, status = client.get(url, "lineups_111.json", lambda p: "home" in p)
    assert payload is None and status == "kein_inhalt"
    assert client.fehler_serie == 0  # kein Struktur-Fehler: Serie bleibt
    assert client.endpunkte["lineups"]["fehler"] == 0
    assert client.endpunkte["lineups"]["leer"] == 1
    marker = data_dir / "raw" / "sofascore" / "lineups_111.leer.json"
    assert marker.is_file()  # Negativ-Marker geschrieben
    # Folge-Lauf: der Marker greift, kein zweiter Abruf, kein Budget.
    payload2, status2 = client.get(url, "lineups_111.json", lambda p: "home" in p)
    assert payload2 is None and status2 == "kein_inhalt"
    assert fetcher.calls == [url]  # nur der erste Lauf hat abgerufen
    assert summary["requests"] == 1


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


# -- Story 10.1: Zuordnung, Strip, Reihenfolge, Kollision --------------------


def test_zweiter_lauf_fuzzt_nicht_mehr(tmp_path):
    """Persistierte Zuordnung: der Folge-Lauf liest sie und fuehrt NULL
    Fuzzy-Vergleiche — die Zuordnung ist identisch, der Score bleibt
    erhalten (eine Grenzwert-Zuordnung muss unterscheidbar bleiben)."""
    data_dir = tmp_path / "data"
    erster = EventResolver(data_dir)
    _run(_staging_db(tmp_path / "lauf1", [GAME]), data_dir, _happy_fetcher(),
         resolver=erster)
    assert erster.fuzzy_vergleiche == 1
    assert erster.zugeordnet(1001).event_id == 111
    assert erster.zugeordnet(1001).score == 1.0

    zweiter = EventResolver(data_dir)
    summary = _run(_staging_db(tmp_path / "lauf2", [GAME]), data_dir, _Fetcher({}),
                   resolver=zweiter)
    assert zweiter.fuzzy_vergleiche == 0
    assert zweiter.zugeordnet(1001) == erster.zugeordnet(1001)
    assert summary["requests"] == 0
    assert summary["zeilen"] == 3


def test_unbekanntes_speicher_format_gilt_als_leer(tmp_path, caplog):
    """Formatversion-Check: eine fremde Version wird nie stillschweigend
    fehlinterpretiert, sie gilt als leer plus Logzeile."""
    data_dir = tmp_path / "data"
    path = data_dir / "raw" / "sofascore" / "event_map.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"format": 99, "zuordnungen": {"1001": {"event_id": 7}}}),
                    encoding="utf-8")
    resolver = EventResolver(data_dir)
    assert resolver.zuordnungen == {}
    assert "Formatversion" in caplog.text


def test_kollision_zweier_spiele_persistiert_nichts(tmp_path, caplog):
    """Eindeutigkeits-Vertrag: zeigen zwei Spiele auf dieselbe event-id, wird
    KEINE Zuordnung persistiert, beide bleiben unmatched und BEIDE verlieren
    ihre Statistik — sonst friert ein Fehlmatch dauerhaft ein."""
    zwilling = [1002, "L1", 2025, "33. Matchday", "2026-05-09",
                "FC Bayern Munchen", "Bayer 04 Leverkusen", None]
    db = _staging_db(tmp_path, [GAME, zwilling])
    data_dir = tmp_path / "data"
    resolver = EventResolver(data_dir)
    summary = _run(db, data_dir, _happy_fetcher(), resolver=resolver)

    assert summary["kollisionen"] == 2
    assert summary["spiele_mit_statistik"] == 0
    assert summary["zeilen"] == 0
    assert _stats_rows(db) == []
    assert resolver.zuordnungen == {}
    assert "kollidiert" in caplog.text or "beide bleiben" in caplog.text
    # Nichts persistiert: die Projektion traegt nur die unmatched-Zeile.
    rows = resolver.source_map_rows({1001, 1002})
    assert rows == [["sofascore", "111", None, "unmatched", None, None]]


def test_kollision_wird_persistiert_und_nicht_neu_gefuzzt(tmp_path):
    """M10: die Kollision wird in event_map.json persistiert. Ein Folge-Lauf
    liest sie, fuzzt das Paar nicht erneut und schreibt die strittige
    Statistik nicht erneut (kein Dauer-Flackern)."""
    zwilling = [1002, "L1", 2025, "33. Matchday", "2026-05-09",
                "FC Bayern Munchen", "Bayer 04 Leverkusen", None]
    data_dir = tmp_path / "data"
    erster = EventResolver(data_dir)
    _run(_staging_db(tmp_path / "lauf1", [GAME, zwilling]), data_dir,
         _happy_fetcher(), resolver=erster)

    # Frischer Resolver: laedt die persistierte Kollision, kein Neu-Fuzzen.
    zweiter = EventResolver(data_dir)
    assert zweiter.kollidiert(1001)
    assert zweiter.kollidiert(1002)
    assert 111 in zweiter.kollidierte_events
    summary = _run(_staging_db(tmp_path / "lauf2", [GAME, zwilling]), data_dir,
                   _Fetcher({}), resolver=zweiter)
    assert zweiter.fuzzy_vergleiche == 0
    assert summary["zeilen"] == 0


def test_source_map_rows_filtert_unbekannte_spiele(tmp_path):
    """Zeilen mit einer canonical_id, die core.game nicht mehr kennt, werden
    beim Projizieren gefiltert (nie eine tote Referenz in der DB). Gesehene
    Events ohne kanonisches Spiel bleiben als unmatched-Zeile stehen."""
    data_dir = tmp_path / "data"
    resolver = EventResolver(data_dir)
    resolver.merke_zuordnung(1001, 111, 0.97)
    resolver.merke_zuordnung(9999, 222, 1.0)  # Spiel nicht mehr im Register
    resolver.merke_events([{"id": 111}, {"id": 333}])
    rows = resolver.source_map_rows({1001})
    assert rows == [
        ["sofascore", "111", 1001, "auto", "fuzzy", 0.97],
        ["sofascore", "333", None, "unmatched", None, None],
    ]
    # Der Schluessel des DQ-Duplikat-Checks (source, source_entity_id) bleibt
    # eindeutig — die Zeile fuer Event 222 faellt komplett weg.
    ids = [row[1] for row in rows]
    assert len(ids) == len(set(ids))


def test_build_phase_holt_juengstes_spiel_zuerst(tmp_path):
    """Die BUILD-Reihenfolge bleibt ORDER BY date DESC (kein Round-Robin):
    das gestern beendete Spiel bekommt seine Statistik vor dem alten."""
    alt = [900, "L1", 2015, "33. Matchday", "2016-05-09",
           "FC Bayern München", "Bayer 04 Leverkusen", None]
    db = _staging_db(tmp_path, [alt, GAME])
    fetcher = _happy_fetcher()
    summary = _run(db, tmp_path / "data", fetcher,
                   config={**CONFIG, "request_budget": 3})
    # Budget 3 reicht genau fuer das juengste Spiel (seasons, events, stats).
    assert summary["spiele_mit_statistik"] == 1
    assert [r[0] for r in _stats_rows(db)] == [1001, 1001, 1001]
    assert fetcher.calls[0] == SEASONS_URL


def test_strip_greift_beim_schreiben_und_beim_lesen(tmp_path):
    """Art. 9 DSGVO: konfigurierte Felder erreichen den Rohbestand nie, und
    ein Alt-Cache mit dem Feld wird beim naechsten Zugriff bereinigt."""
    data_dir = tmp_path / "data"
    url = f"{SOFASCORE_API}/event/111/lineups"
    payload = {
        "confirmed": True,
        "home": {"players": [{"player": {"name": "A"}}],
                 "missingPlayers": [{"reason": 1, "type": "missing"}]},
        "away": {"players": [], "missingPlayers": []},
    }
    summary = {"requests": 0, "cache_treffer": 0, "uebersprungen_404": 0}
    client = SofascoreClient(
        data_dir, 10, _Fetcher({url: payload}), Throttle(0), summary,
        strip_fields={"lineups": ["missingPlayers"]},
    )
    geholt, status = client.get(url, "lineups_111.json", lambda p: "home" in p)
    assert status == "netz"
    assert "missingPlayers" not in geholt["home"]
    datei = data_dir / "raw" / "sofascore" / "lineups_111.json"
    assert "missingPlayers" not in datei.read_text(encoding="utf-8")

    # Alt-Cache (vor dem Strip geschrieben): der naechste Lesezugriff raeumt.
    datei.write_text(json.dumps(payload), encoding="utf-8")
    gelesen, status = client.get(url, "lineups_111.json", lambda p: "home" in p)
    assert status == "cache"
    assert "missingPlayers" not in gelesen["home"]
    assert "missingPlayers" not in datei.read_text(encoding="utf-8")


def test_cache_sweep_raeumt_den_ganzen_bestand(tmp_path):
    """Der Sweep geht ueber ALLE Dateien, nicht nur ueber die, die zufaellig
    noch gelesen werden — "wird bereinigt, falls wir nochmal hinschauen" ist
    kein Art.-9-Argument."""
    raw = tmp_path / "data" / "raw" / "sofascore"
    raw.mkdir(parents=True)
    (raw / "lineups_111.json").write_text(
        json.dumps({"home": {"missingPlayers": [{"reason": 1}]}}), encoding="utf-8"
    )
    (raw / "lineups_222.json").write_text(json.dumps({"home": {}}), encoding="utf-8")
    (raw / "statistics_111.json").write_text(
        json.dumps({"statistics": [], "missingPlayers": [1]}), encoding="utf-8"
    )
    bilanz = sweep_cache(tmp_path / "data", {"lineups": ["missingPlayers"]})
    assert bilanz == {"geprueft": 2, "bereinigt": 1, "felder": 1, "unlesbar": 0}
    assert "missingPlayers" not in (raw / "lineups_111.json").read_text(encoding="utf-8")
    # Nur konfigurierte Endpunkte werden angefasst: statistics bleibt, wie es ist.
    assert "missingPlayers" in (raw / "statistics_111.json").read_text(encoding="utf-8")


def test_request_bilanz_je_endpunkt(tmp_path):
    """AR-18: das Summary traegt je Endpunkt, was angefordert, aus dem Cache
    bedient, real ueber das Netz geholt und vom Budget abgeschnitten wurde."""
    data_dir = tmp_path / "data"
    erster = _run(_staging_db(tmp_path / "lauf1", [GAME]), data_dir, _happy_fetcher())
    assert erster["endpunkte"]["statistics"] == {
        "angefordert": 1, "cache": 0, "netz": 1,
        "budget_abgeschnitten": 0, "fehler": 0, "leer": 0,
    }
    zweiter = _run(_staging_db(tmp_path / "lauf2", [GAME]), data_dir, _Fetcher({}))
    assert zweiter["endpunkte"]["statistics"]["cache"] == 1
    assert zweiter["endpunkte"]["statistics"]["netz"] == 0


# -- Story 10.1: Config-Haertung und Endpunkt-Allow-List (N1, N2, N7) --------


def test_endpunkt_name_ist_allow_list():
    """N2: bekannte Endpunkte werden erkannt, event_map.json (die Pipeline
    schreibt es selbst) ist KEIN Endpunkt 'event'."""
    from squadvector_pipeline.snapshot.match_stats import endpunkt_name

    assert endpunkt_name("statistics_111.json") == "statistics"
    assert endpunkt_name("graph_111.json") == "graph"
    assert endpunkt_name("event_map.json") is None
    assert endpunkt_name("irgendwas_1.json") is None


def test_validate_cache_config_lehnt_pflichtfeld_ab():
    """N7: ein Strip-Feld, das der Endpunkt-Validator als Pflichtfeld prueft,
    machte jede Cache-Datei ungueltig — der Cache traefe nie mehr."""
    from squadvector_pipeline.snapshot.match_stats import validate_cache_config

    with pytest.raises(SnapshotError, match="Pflichtfeld"):
        validate_cache_config({"cache": {"strip_fields": {"statistics": ["statistics"]}}})


def test_validate_sofascore_fenster_ohne_tournaments_ist_fehler():
    """N1: ein gesetztes Fenster bei leerem match_stats.tournaments ist ein
    Fehler, kein stiller Uebersprung — sonst ist keine Fenster-Liga pruefbar."""
    from squadvector_pipeline.snapshot.match_stats import validate_sofascore_config

    domain = {
        "match_stats": {"tournaments": {}},
        "sofascore": {
            "backfill": {
                "request_budget": 10,
                "throttle_seconds": 1.0,
                "abort_on_status": [403],
                "max_fehler_serie": 5,
                "fenster": [{"ligen": ["L1"], "saisons": [2024]}],
            }
        },
    }
    with pytest.raises(SnapshotError, match="tournaments ist leer"):
        validate_sofascore_config(domain)


# --- Story 10.4: volle Team-Kategorien (Lang-Tabelle) und Bild-Vorlagen ------

KATALOG_DOMAIN = {
    "statistik_kategorien": {
        "gruppen": ["Spielübersicht", "Schüsse"],
        "kategorien": [
            {"key": "ballPossession", "name": "Ballbesitz",
             "gruppe": "Spielübersicht", "ganzzahl": True, "einheit": "%"},
            {"key": "expectedGoals", "name": "xG",
             "gruppe": "Spielübersicht", "ganzzahl": False},
            {"key": "shotsOnGoal", "name": "Schüsse aufs Tor",
             "gruppe": "Schüsse", "ganzzahl": True},
            # Gesamt-only-Kategorie (die Quelle fuehrt sie nur in ALL).
            {"key": "touchesInOppBox", "name": "Ballkontakte Strafraum",
             "gruppe": "Spielübersicht", "ganzzahl": True},
        ],
    }
}
KATALOG = validate_statistik_kategorien_config(KATALOG_DOMAIN)


def _kat_rows(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "SELECT game_id, periode, gruppe, gruppe_reihenfolge, kategorie, "
            "label, einheit, ganzzahl, reihenfolge, heim, auswaerts, quelle "
            "FROM stats.match_stats_kategorie "
            "ORDER BY game_id, periode, gruppe_reihenfolge, reihenfolge"
        ).fetchall()
    finally:
        con.close()


def test_kategorie_parse_volle_kategorien_und_gruppen():
    """Volle Kategorien je Periode in Config-Reihenfolge und Gruppe; die nur
    als Gesamtwert vorliegende Kategorie taucht nur unter gesamt auf."""
    payload = {
        "statistics": [
            _period(
                "ALL",
                [
                    _item("ballPossession", 55, 45),
                    _item("expectedGoals", 0.98, 1.37),
                    _item("shotsOnGoal", 5, 6),
                    _item("touchesInOppBox", 20, 8),
                ],
            ),
            _period("1ST", [_item("ballPossession", 60, 40), _item("shotsOnGoal", 3, 2)]),
        ]
    }
    rows = parse_statistik_kategorie_rows(payload, 7, KATALOG)
    per_gesamt = [r for r in rows if r[1] == "gesamt"]
    per_1hz = [r for r in rows if r[1] == "1hz"]
    # gesamt traegt alle vier in Config-Reihenfolge, 1hz nur die zwei
    # vorhandenen (nie 0).
    assert [r[4] for r in per_gesamt] == [
        "ballPossession", "expectedGoals", "shotsOnGoal", "touchesInOppBox",
    ]
    assert [r[4] for r in per_1hz] == ["ballPossession", "shotsOnGoal"]
    # Gesamt-only: touchesInOppBox nie in einer Halbzeit.
    assert not any(r[4] == "touchesInOppBox" and r[1] != "gesamt" for r in rows)
    # Gruppe, Reihenfolge, Einheit und heim/auswaerts der ersten Zeile.
    bp = per_gesamt[0]
    assert (bp[2], bp[3], bp[6], bp[9], bp[10], bp[11]) == (
        "Spielübersicht", 0, "%", 55, 45, "sofascore",
    )


def test_kategorie_parse_fehlende_kategorie_ohne_zeile():
    """Eine im Payload fehlende Kategorie erzeugt keine Zeile (NULL, nie 0)."""
    payload = {"statistics": [_period("ALL", [_item("shotsOnGoal", 4, 2)])]}
    rows = parse_statistik_kategorie_rows(payload, 7, KATALOG)
    keys = {r[4] for r in rows}
    assert keys == {"shotsOnGoal"}  # ballPossession/xG/touches fehlen -> keine Zeile


def test_kategorie_parse_prozent_ausserhalb_wird_null():
    """Ein Prozentwert ausserhalb 0..100 wird NULL (unbekannt), nie geklemmt."""
    payload = {
        "statistics": [_period("ALL", [_item("ballPossession", 155, 45)])]
    }
    rows = parse_statistik_kategorie_rows(payload, 7, KATALOG)
    bp = next(r for r in rows if r[4] == "ballPossession")
    assert (bp[9], bp[10]) == (None, 45)  # heim NULL, auswaerts bleibt


def test_run_schreibt_lang_tabelle_mit_katalog(tmp_path):
    """run_match_stats_step fuellt stats.match_stats_kategorie aus demselben
    Payload wie die schmale Tabelle, ohne zusaetzlichen Request."""
    db = _staging_db(tmp_path, [GAME])
    fetcher = _happy_fetcher()
    summary = _run(db, tmp_path / "data", fetcher)  # ohne Katalog
    assert summary["kategorie_zeilen"] == 0  # kein Katalog -> Tabelle leer
    # Mit Katalog: dieselben drei Perioden, jede mit den vorhandenen Kategorien.
    db2 = _staging_db(tmp_path / "z", [GAME])
    fetcher2 = _happy_fetcher()
    summary2 = run_match_stats_step(
        db2, tmp_path / "z" / "data", {},
        config=CONFIG, statistik_kategorien=KATALOG,
        fetch_json=fetcher2, throttle=Throttle(0),
    )
    assert summary2["kategorie_zeilen"] > 0
    rows = _kat_rows(db2)
    perioden = {r[1] for r in rows}
    assert perioden == {"gesamt", "1hz", "2hz"}
    # ballPossession und shotsOnGoal liegen in allen drei Perioden vor.
    bp = [r for r in rows if r[4] == "ballPossession"]
    assert {r[1] for r in bp} == {"gesamt", "1hz", "2hz"}


def test_validate_statistik_kategorien_normiert_reihenfolge():
    """Der Validator liefert den Katalog in Config-Reihenfolge mit aufgeloester
    gruppe_reihenfolge und globaler reihenfolge."""
    assert [e["key"] for e in KATALOG][:2] == ["ballPossession", "expectedGoals"]
    assert KATALOG[0]["gruppe_reihenfolge"] == 0
    assert KATALOG[2]["gruppe"] == "Schüsse" and KATALOG[2]["gruppe_reihenfolge"] == 1
    assert [e["reihenfolge"] for e in KATALOG] == [0, 1, 2, 3]


@pytest.mark.parametrize(
    "section, fehler",
    [
        ({"gruppen": [], "kategorien": []}, "gruppen muss eine nicht-leere"),
        (
            {"gruppen": ["A"], "kategorien": [
                {"key": "x", "name": "X", "gruppe": "B", "ganzzahl": True}]},
            "keine der in statistik_kategorien.gruppen",
        ),
        (
            {"gruppen": ["A"], "kategorien": [
                {"key": "x", "name": "X", "gruppe": "A", "ganzzahl": True},
                {"key": "x", "name": "Y", "gruppe": "A", "ganzzahl": True}]},
            "ist doppelt",
        ),
        (
            {"gruppen": ["A"], "kategorien": [
                {"key": "x", "name": "X", "gruppe": "A", "ganzzahl": "ja"}]},
            "ganzzahl muss true oder false",
        ),
    ],
)
def test_validate_statistik_kategorien_deutsche_fehler(section, fehler):
    with pytest.raises(SnapshotError, match=fehler):
        validate_statistik_kategorien_config({"statistik_kategorien": section})


@pytest.mark.parametrize(
    "section, fehler",
    [
        ({"aktiv": True, "spielerfoto": "x", "wappen": "w/{id}/{groesse}"}, "spielerfoto muss die Platzhalter"),
        ({"aktiv": True, "spielerfoto": "p/{id}", "wappen": "w/{id}"}, "wappen muss die Platzhalter"),
        ({"aktiv": "ja", "spielerfoto": "p/{id}", "wappen": "w/{id}/{groesse}"}, "aktiv muss true oder false"),
    ],
)
def test_validate_bild_templates_deutsche_fehler(section, fehler):
    with pytest.raises(SnapshotError, match=fehler):
        validate_bild_templates_config({"bild_templates": section})


def test_validate_bild_templates_akzeptiert_gueltige_vorlagen():
    section = {
        "aktiv": True,
        "spielerfoto": "https://api.sofascore.com/api/v1/player/{id}/image",
        "wappen": "https://tmssl.akamaized.net/images/wappen/{groesse}/{id}.png",
    }
    assert validate_bild_templates_config({"bild_templates": section}) == section


def test_dq_config_hat_duplikat_ziel_fuer_lang_tabelle():
    """H4: Die Lang-Tabelle braucht ein DQ-Duplikat-Gate auf
    (game_id, periode, kategorie) — sonst rendern doppelte Build-Zeilen still
    als doppelte Balken (der API-Reader haette keinen Bestand-Schutz)."""
    from pathlib import Path

    import yaml

    domain = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "configs" / "domain.yaml").read_text(
            "utf-8"
        )
    )
    ziele = {
        t["table"]: t["key_columns"] for t in domain["dq"]["duplicates"]["targets"]
    }
    assert ziele["stats.match_stats_kategorie"] == ["game_id", "periode", "kategorie"]
