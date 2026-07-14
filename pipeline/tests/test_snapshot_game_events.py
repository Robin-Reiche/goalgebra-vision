"""Event-Timeline-Build-Schritt (Story 2.4): Parsing, Quellen-Wahl, Momentum.

Netzfrei: die TM-Datei liegt als kleine CSV-GZ-Fixture unter
DATA_DIR/raw/transfermarkt/ (cache-first heisst: vorhandene Datei wird nie
neu geladen), alle Sofascore-Antworten kommen als JSON-Fixtures ueber den
injizierbaren ``fetch_json``-Parameter; der no_network-Guard sichert das ab.
"""

import gzip
import io
import logging
from datetime import datetime, timezone

import duckdb
import polars as pl
import pytest

from squadvector_pipeline.inventory.throttle import Throttle
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.game_events import (
    QUELLE_EIGEN,
    QUELLE_SOFASCORE,
    QUELLE_TM,
    EventZeile,
    compute_momentum,
    parse_graph_points,
    parse_incidents,
    parse_kartenfarbe,
    run_game_events_step,
    validate_game_events_config,
    validate_momentum_config,
)
from squadvector_pipeline.snapshot.match_stats import SOFASCORE_API, FetchFehler

pytestmark = pytest.mark.usefixtures("no_network")

KICKOFF = datetime(2026, 5, 9, 13, 30, tzinfo=timezone.utc)
START_TS = int(KICKOFF.timestamp())

SEASONS_URL = f"{SOFASCORE_API}/unique-tournament/35/seasons"
EVENTS_URL = f"{SOFASCORE_API}/unique-tournament/35/season/77333/events/round/33"
INCIDENTS_URL = f"{SOFASCORE_API}/event/111/incidents"
GRAPH_URL = f"{SOFASCORE_API}/event/111/graph"

SEASONS_PAYLOAD = {
    "seasons": [{"name": "Bundesliga 25/26", "year": "25/26", "id": 77333}]
}
EVENTS_PAYLOAD = {
    "events": [
        {
            "id": 111,
            "startTimestamp": START_TS,
            "homeTeam": {"name": "FC Bayern München"},
            "awayTeam": {"name": "Bayer 04 Leverkusen"},
        }
    ],
    "hasNextPage": False,
}

CONFIG = {"request_budget": 40}
MOMENTUM_CONFIG = {
    "fenster_minuten": 10,
    "glaettung_minuten": 3,
    "gewichte": {"tor": 1.0, "karte": 0.5, "wechsel": 0.2},
}

# TM-Fixture: Spiel 1001 (Bayern 27 vs. Leverkusen 15, beendet) mit Tor,
# Karte, Wechsel plus Unfug-Zeilen (Minute -1, Shootout-Typ).
TM_EVENT_ROWS = [
    # (game_id, minute, type, club_id, player_id, description, in, assist)
    (1001, 23, "Goals", 27, 501, ", Right-footed shot, 1:0", None, 502),
    (1001, 57, "Cards", 15, 601, "1. Yellow card  , Foul", None, None),
    (1001, 78, "Substitutions", 27, 503, ", Tactical", 504, None),
    (1001, -1, "Cards", 15, 601, "2. Yellow card", None, None),  # Unfug-Minute
    (1001, 119, "Shootout", 27, 501, "Penalty", None, None),  # fremder Typ
    # Spiel 9999 ist nicht in core.game: wird weggefiltert.
    (9999, 10, "Goals", 1, 1, None, None, None),
]

# Volles players-Register: 501/601/503/504 vorhanden, 502 fehlt absichtlich
# (Nachtrag ohne Namen), core.player traegt anfangs nur 501.
PLAYERS_ROWS = [
    (501, "Harry Kane"),
    (601, "Granit Xhaka"),
    (503, "Jamal Musiala"),
    (504, "Thomas Müller"),
]


def _write_csv_gz(path, frame):
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    frame.write_csv(buffer)
    path.write_bytes(gzip.compress(buffer.getvalue()))


def _write_fixtures(data_dir, tm_rows=TM_EVENT_ROWS):
    _write_csv_gz(
        data_dir / "raw" / "transfermarkt" / "game_events.csv.gz",
        pl.DataFrame(
            [
                {
                    "game_event_id": f"e{i}",
                    "date": "2026-05-09",
                    "game_id": r[0],
                    "minute": r[1],
                    "type": r[2],
                    "club_id": r[3],
                    "club_name": "x",
                    "player_id": r[4],
                    "description": r[5],
                    "player_in_id": r[6],
                    "player_assist_id": r[7],
                }
                for i, r in enumerate(tm_rows)
            ]
        ),
    )
    _write_csv_gz(
        data_dir / "raw" / "transfermarkt" / "players.csv.gz",
        pl.DataFrame(
            [{"player_id": pid, "name": name} for pid, name in PLAYERS_ROWS]
        ),
    )


def _staging_db(tmp_path, games=None):
    """Minimale Staging-DB: core.game und core.player wie nach dem Mapping."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("core", "stats"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, competition_id VARCHAR, "
            "season BIGINT, round VARCHAR, date DATE, home_club_id BIGINT, "
            "away_club_id BIGINT, home_club_name VARCHAR, "
            "away_club_name VARCHAR, kickoff_utc TIMESTAMP, status VARCHAR)"
        )
        con.execute(
            "CREATE TABLE core.player (player_id BIGINT, name VARCHAR, "
            "first_name VARCHAR, last_name VARCHAR, date_of_birth DATE, "
            "position VARCHAR, sub_position VARCHAR, current_club_id BIGINT, "
            "current_club_name VARCHAR, competition_id VARCHAR, "
            "country_of_citizenship VARCHAR, market_value_in_eur DOUBLE, "
            "last_season BIGINT, player_code VARCHAR)"
        )
        con.execute(
            "INSERT INTO core.player (player_id, name) VALUES (501, 'Harry Kane')"
        )
        default_games = [
            [1001, "L1", 2025, "33. Matchday", "2026-05-09", 27, 15,
             "FC Bayern München", "Bayer 04 Leverkusen",
             "2026-05-09 13:30:00", "beendet"],
        ]
        for row in games if games is not None else default_games:
            con.execute(
                "INSERT INTO core.game VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                row,
            )
    finally:
        con.close()
    return db_path


def _rows(db_path, table, order):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(f"SELECT * FROM {table} ORDER BY {order}").fetchall()
    finally:
        con.close()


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


def _run(db_path, data_dir, fetcher, config=CONFIG):
    return run_game_events_step(
        db_path,
        data_dir,
        {},
        config=config,
        momentum_config=MOMENTUM_CONFIG,
        # Kuratiertes Turnier-Mapping (Datenparitaet 2026-07-13): der Build
        # reicht match_stats.tournaments durch.
        tournaments={"L1": 35},
        fetch_json=fetcher,
        throttle=Throttle(0),
    )


def test_tm_events_werden_kanonisiert(tmp_path):
    """Voller TM-Durchlauf ohne Sofascore-Treffer: Typen, Tupel (Periode
    abgeleitet, Zusatz NULL), Kartenfarbe, Heim/Auswaerts, Herkunft."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["spiele_mit_events"] == 1
    assert summary["event_zeilen"] == 3
    assert summary["verworfene_minuten"] == 1  # Minute -1
    assert summary["verworfene_typen"] == 1  # Shootout
    rows = _rows(db, "stats.game_event", "event_id")
    # (game_id, event_id, typ, periode, minute, added, karten_typ, heim,
    #  club_id, player_id, assist, player_in, quelle)
    assert [(r[2], r[3], r[4], r[5]) for r in rows] == [
        ("tor", 1, 23, None),
        ("karte", 2, 57, None),
        ("wechsel", 2, 78, None),
    ]
    tor, karte, wechsel = rows
    assert (tor[7], tor[9], tor[10], tor[12]) == (True, 501, 502, QUELLE_TM)
    assert (karte[6], karte[7]) == ("gelb", False)
    assert (wechsel[9], wechsel[11]) == (503, 504)
    # Vierstelliger Suffix: String-Sortierung bis 9999 Events je Spiel.
    assert {r[1] for r in rows} == {"1001_0000", "1001_0001", "1001_0002"}


def test_core_player_nachtrag_mit_logzeile(tmp_path, caplog):
    """Event-Spieler ohne Register-Eintrag bekommen (player_id, name) aus dem
    vollen players-Register; IDs ohne Namen bleiben ohne Link (AR-5)."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    # 601, 503, 504 nachgetragen; 502 fehlt auch im vollen Register.
    assert summary["nachtrag_spieler"] == 3
    assert summary["nachtrag_ohne_name"] == 1
    assert "nachgetragen" in caplog.text
    con = duckdb.connect(str(db), read_only=True)
    try:
        rows = dict(
            con.execute("SELECT player_id, name FROM core.player").fetchall()
        )
        leer = con.execute(
            "SELECT position, last_season FROM core.player WHERE player_id = 601"
        ).fetchone()
    finally:
        con.close()
    assert rows == {
        501: "Harry Kane",
        601: "Granit Xhaka",
        503: "Jamal Musiala",
        504: "Thomas Müller",
    }
    assert leer == (None, None)  # Minimal-Zeile: alle anderen Spalten NULL


INCIDENTS_PAYLOAD = {
    "incidents": [
        {"incidentType": "period", "text": "HT"},
        {
            "incidentType": "goal",
            "incidentClass": "regular",
            "time": 45,
            "addedTime": 2,
            "isHome": True,
            "player": {"name": "Harry Kane"},
            "assist1": {"name": "Jamal Musiala"},
        },
        {
            "incidentType": "card",
            "incidentClass": "yellow",
            "time": 57,
            "isHome": False,
            "player": {"name": "Granit Xhaka"},
        },
        {
            "incidentType": "substitution",
            "time": 78,
            "isHome": True,
            "playerOut": {"name": "Jamal Musiala"},
            "playerIn": {"name": "Thomas Müller"},
        },
    ]
}


def test_sofascore_gewinnt_je_spiel_komplett(tmp_path):
    """Erfolgreiche incidents ersetzen die TM-Zeilen des Spiels komplett:
    echtes Tupel (45+2), Kartenfarbe aus incidentClass, kanonische
    player_ids per Namens-Match, Herkunft sofascore — nie gemischt."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: INCIDENTS_PAYLOAD,
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["sofascore_spiele"] == 1
    rows = _rows(db, "stats.game_event", "event_id")
    assert {r[12] for r in rows} == {QUELLE_SOFASCORE}
    tor = rows[0]
    assert (tor[2], tor[3], tor[4], tor[5]) == ("tor", 1, 45, 2)
    assert (tor[7], tor[8]) == (True, 27)  # heim, kanonische club_id
    assert (tor[9], tor[10]) == (501, 503)  # Kane, Vorlage Musiala
    karte = rows[1]
    assert (karte[6], karte[9]) == ("gelb", 601)
    wechsel = rows[2]
    assert (wechsel[9], wechsel[11]) == (503, 504)  # aus: Musiala, ein: Müller


def test_strukturbruch_der_incidents_degradiert_auf_tm(tmp_path, caplog):
    """Community-dokumentierter Endpoint: ein relevantes Incident ohne
    plausible Minute macht die Antwort unbrauchbar — TM bleibt, Logzeile,
    kein Abbruch, kein zeilenweises Mischen."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    kaputt = {
        "incidents": [
            {"incidentType": "goal", "time": "kaputt", "isHome": True},
        ]
    }
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: kaputt,
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["sofascore_strukturfehler"] == 1
    assert summary["sofascore_spiele"] == 0
    assert "strukturell" in caplog.text
    rows = _rows(db, "stats.game_event", "event_id")
    assert {r[12] for r in rows} == {QUELLE_TM}
    assert len(rows) == 3


def test_leere_incidents_behalten_tm_zeilen(tmp_path):
    """Eine gueltige, aber ereignislose incidents-Antwort ersetzt nichts:
    lieber die TM-Timeline als Datenverlust."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: {"incidents": [{"incidentType": "period", "text": "FT"}]},
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["sofascore_spiele"] == 0
    assert {r[12] for r in _rows(db, "stats.game_event", "event_id")} == {QUELLE_TM}


def test_momentum_eigene_berechnung_als_fallback_ohne_graph(tmp_path):
    """Spiel mit Events, aber ohne Quell-Graph (404): die eigene Reihe ist
    der Fallback — volle Spielzeit, Werte in -100..100, fest gegen das
    Tor-Gewicht normalisiert (ein Tor im Fenster = Ausschlag 80,
    spieluebergreifend vergleichbar), Herkunft eigene-berechnung."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["momentum_reihen_eigen"] == 1
    assert summary["momentum_reihen_graph"] == 0
    rows = _rows(db, "stats.game_momentum", "minute")
    assert len(rows) == 90  # volle Spielzeit, keine Event-Minute > 90
    assert {r[3] for r in rows} == {QUELLE_EIGEN}
    werte = [r[2] for r in rows]
    assert all(-100 <= w <= 100 for w in werte)
    # Feste Referenz: das eine Tor im Fenster ist Ausschlag 80, nie 100.
    assert max(abs(w) for w in werte) == 80.0
    # Minute 24 liegt im Fenster nach dem Bayern-Tor (Minute 23): Heim-Druck.
    assert dict((r[1], r[2]) for r in rows)[24.0] > 0


def test_graph_ist_primaerquelle_fuer_spiel_ohne_events(tmp_path):
    """Beendetes Spiel ohne TM-Events: Momentum kommt aus event/{id}/graph
    (Primaerquelle), Herkunft sofascore; eine Timeline entsteht nicht."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir, tm_rows=[])
    db = _staging_db(tmp_path)
    graph = {"graphPoints": [{"minute": 1, "value": 10}, {"minute": 90.5, "value": -35}]}
    fetcher = _Fetcher(
        {SEASONS_URL: SEASONS_PAYLOAD, EVENTS_URL: EVENTS_PAYLOAD, GRAPH_URL: graph}
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["momentum_reihen_graph"] == 1
    assert summary["graph_geladen"] == 1
    assert summary["spiele_mit_events"] == 0
    rows = _rows(db, "stats.game_momentum", "minute")
    assert [(r[1], r[2], r[3]) for r in rows] == [
        (1.0, 10.0, QUELLE_SOFASCORE),
        (90.5, -35.0, QUELLE_SOFASCORE),
    ]
    assert _rows(db, "stats.game_event", "event_id") == []


def test_graph_gewinnt_vor_der_eigenen_berechnung(tmp_path):
    """Prioritaets-Inversion (Produktentscheidung 2026-07-12): ein Spiel
    MIT TM-Events und verfuegbarem Quell-Graph bekommt die Momentum-Reihe
    aus dem Graph (quelle sofascore), die eigene Berechnung entfaellt —
    die Timeline bleibt davon unberuehrt."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    graph = {"graphPoints": [{"minute": 1, "value": 12}, {"minute": 90, "value": -8}]}
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: graph,
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["momentum_reihen_graph"] == 1
    assert summary["momentum_reihen_eigen"] == 0
    assert summary["graph_geladen"] == 1
    rows = _rows(db, "stats.game_momentum", "minute")
    assert {r[3] for r in rows} == {QUELLE_SOFASCORE}
    # Die Timeline kommt weiter aus den TM-Zeilen.
    assert summary["spiele_mit_events"] == 1
    assert {r[12] for r in _rows(db, "stats.game_event", "event_id")} == {QUELLE_TM}


def test_plausibilitaet_tor_marker_liegen_im_reihen_zeitbereich(tmp_path):
    """Plausibilitaets-Test (AC): jede Tor-Minute (inkl. Zusatz) liegt
    innerhalb des Zeitbereichs der Momentum-Reihe desselben Spiels."""
    data_dir = tmp_path / "data"
    # Tor in der Nachspielzeit (flache TM-Minute 94): die Reihe muss bis
    # mindestens 94 laufen.
    _write_fixtures(
        data_dir,
        tm_rows=[
            (1001, 23, "Goals", 27, 501, ", shot, 1:0", None, None),
            (1001, 94, "Goals", 15, 601, ", header, 1:1", None, None),
        ],
    )
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    _run(db, data_dir, fetcher)
    con = duckdb.connect(str(db), read_only=True)
    try:
        tore = con.execute(
            "SELECT game_id, minute + coalesce(minute_added, 0) "
            "FROM stats.game_event WHERE typ = 'tor'"
        ).fetchall()
        bereiche = dict(
            con.execute(
                "SELECT game_id, max(minute) FROM stats.game_momentum GROUP BY game_id"
            ).fetchall()
        )
        minima = dict(
            con.execute(
                "SELECT game_id, min(minute) FROM stats.game_momentum GROUP BY game_id"
            ).fetchall()
        )
    finally:
        con.close()
    assert tore, "Fixture ohne Tore prueft nichts"
    for game_id, marker_minute in tore:
        assert minima[game_id] <= marker_minute <= bereiche[game_id]


def test_fehlende_tm_datei_degradiert_statt_abzubrechen(tmp_path, caplog, monkeypatch):
    """Kein Cache und kein Netz (OSError im Download): die Phase legt leere
    Tabellen an, loggt die Degradation und bricht den Build nie ab."""
    import urllib.request

    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")

    def _kein_netz(*args, **kwargs):
        raise OSError("kein Netz im Test")

    monkeypatch.setattr(urllib.request, "urlopen", _kein_netz)
    data_dir = tmp_path / "data"
    _write_csv_gz(
        data_dir / "raw" / "transfermarkt" / "players.csv.gz",
        pl.DataFrame([{"player_id": 1, "name": "x"}]),
    )
    db = _staging_db(tmp_path)
    # Budget 0: die Sofascore-Discovery bleibt in diesem Test aus.
    summary = _run(db, data_dir, _Fetcher({}), config={"request_budget": 0})
    assert summary["event_zeilen"] == 0
    assert "degradiert" in caplog.text
    assert _rows(db, "stats.game_event", "event_id") == []
    assert _rows(db, "stats.game_momentum", "minute") == []


def test_kaputte_tm_datei_degradiert_und_invalidiert(tmp_path, caplog):
    """Korruptes gz degradiert die Phase (leere Tabellen, Logzeile) und
    entfernt die Cache-Datei fuer den naechsten Lauf."""
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    target = data_dir / "raw" / "transfermarkt" / "game_events.csv.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(b"kein gzip")
    _write_csv_gz(
        data_dir / "raw" / "transfermarkt" / "players.csv.gz",
        pl.DataFrame([{"player_id": 1, "name": "x"}]),
    )
    db = _staging_db(tmp_path)
    summary = _run(db, data_dir, _Fetcher({}), config={"request_budget": 0})
    assert summary["tm_zeilen"] == 0
    assert summary["event_zeilen"] == 0
    assert "degradiert" in caplog.text
    assert not target.exists()  # invalidiert: naechster Lauf laedt frisch
    assert _rows(db, "stats.game_event", "event_id") == []


def test_strukturell_abweichende_tm_datei_degradiert(tmp_path, caplog):
    """Fehlende Katalog-Spalte: Degradation mit Logzeile, keine Zeilen."""
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    _write_csv_gz(
        data_dir / "raw" / "transfermarkt" / "game_events.csv.gz",
        pl.DataFrame([{"game_id": 1001, "minute": 5}]),  # type etc. fehlen
    )
    _write_csv_gz(
        data_dir / "raw" / "transfermarkt" / "players.csv.gz",
        pl.DataFrame([{"player_id": 1, "name": "x"}]),
    )
    db = _staging_db(tmp_path)
    summary = _run(db, data_dir, _Fetcher({}), config={"request_budget": 0})
    assert summary["event_zeilen"] == 0
    assert "Datenkatalog" in caplog.text


def test_budget_erschoepft_laesst_anreicherung_offen(tmp_path):
    """Budget 0: TM-Zeilen entstehen trotzdem (der TM-Download ist kein
    Sofascore-Request), die Anreicherung bleibt fuer den naechsten Lauf."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    fetcher = _Fetcher({})
    summary = _run(db, data_dir, fetcher, config={"request_budget": 0})
    assert fetcher.calls == []
    assert summary["event_zeilen"] == 3
    assert summary["budget_offen"] == 1
    assert {r[12] for r in _rows(db, "stats.game_event", "event_id")} == {QUELLE_TM}


def test_parse_kartenfarbe_nur_bei_eindeutigem_muster():
    assert parse_kartenfarbe("1. Yellow card  , Foul") == "gelb"
    assert parse_kartenfarbe("Red card  , Violent conduct") == "rot"
    assert parse_kartenfarbe("Second yellow  , Taking off shirt") == "gelbrot"
    assert parse_kartenfarbe("Yellow then red confusion") is None  # mehrdeutig
    assert parse_kartenfarbe("Vered Foulspiel") is None  # kein Wortgrenzen-Treffer
    assert parse_kartenfarbe(None) is None
    assert parse_kartenfarbe(", Unsporting behaviour") is None


def test_compute_momentum_karte_zaehlt_fuers_gegenteam():
    """Eine Karte gegen Auswaerts drueckt das Momentum Richtung Heim."""
    zeilen = [
        EventZeile(
            typ="karte", periode=2, minute=60, minute_added=None,
            karten_typ="gelb", heim=False, club_id=15, player_id=None,
            assist_player_id=None, player_in_id=None, quelle=QUELLE_TM,
        )
    ]
    reihe = compute_momentum(
        zeilen, fenster_minuten=10, glaettung_minuten=1,
        gewichte={"tor": 1.0, "karte": 0.5, "wechsel": 0.2},
    )
    werte = dict(reihe)
    # Karte gegen Auswaerts = Heim-Druck; feste Referenz: Gewicht 0.5
    # relativ zum Tor-Gewicht 1.0 ist Ausschlag 40 (0.5 * 80), nie 100.
    assert werte[60.0] == 40.0
    assert werte[45.0] == 0.0
    assert len(reihe) == 90


def test_compute_momentum_feste_referenz_und_kappung():
    """Ein Tor im Fenster ist in JEDEM Spiel Ausschlag 80 (vergleichbar),
    mehr Druck als ein Tor plus Rest wird bei 100 gekappt."""
    tor = dict(
        typ="tor", periode=1, minute=10, minute_added=None, karten_typ=None,
        heim=True, club_id=1, player_id=None, assist_player_id=None,
        player_in_id=None, quelle=QUELLE_TM,
    )
    gewichte = {"tor": 1.0, "karte": 0.5, "wechsel": 0.2}
    reihe = compute_momentum(
        [EventZeile(**tor)],
        fenster_minuten=10, glaettung_minuten=1, gewichte=gewichte,
    )
    assert dict(reihe)[10.0] == 80.0
    reihe = compute_momentum(
        [EventZeile(**tor), EventZeile(**{**tor, "minute": 11})],
        fenster_minuten=10, glaettung_minuten=1, gewichte=gewichte,
    )
    assert dict(reihe)[11.0] == 100.0  # zwei Tore im Fenster: 160 gekappt


def test_compute_momentum_nachspielzeit_verlaengert_die_reihe():
    zeilen = [
        EventZeile(
            typ="tor", periode=2, minute=90, minute_added=4, karten_typ=None,
            heim=True, club_id=27, player_id=None, assist_player_id=None,
            player_in_id=None, quelle=QUELLE_SOFASCORE,
        )
    ]
    reihe = compute_momentum(
        zeilen, fenster_minuten=10, glaettung_minuten=1,
        gewichte={"tor": 1.0, "karte": 0.5, "wechsel": 0.2},
    )
    assert reihe[-1][0] == 94.0  # bis zur letzten Event-Minute inkl. Zusatz


def test_compute_momentum_ohne_zuordenbare_events_liefert_keine_reihe():
    zeilen = [
        EventZeile(
            typ="tor", periode=1, minute=10, minute_added=None, karten_typ=None,
            heim=None, club_id=None, player_id=None, assist_player_id=None,
            player_in_id=None, quelle=QUELLE_TM,
        )
    ]
    assert compute_momentum(
        zeilen, fenster_minuten=10, glaettung_minuten=3,
        gewichte={"tor": 1.0, "karte": 0.5, "wechsel": 0.2},
    ) == []


def test_parse_incidents_defensiv():
    """Kein incidents-Feld, kaputte Zeile, unbekannte incidentClass."""
    assert parse_incidents(
        {"anders": []}, home_club_id=1, away_club_id=2, kandidaten={}
    ) is None
    assert parse_incidents(
        {"incidents": ["kein dict"]}, home_club_id=1, away_club_id=2, kandidaten={}
    ) is None
    # Negative Zeit (Karte vor Anpfiff/nach Abpfiff): Einzelfall wird
    # uebersprungen, die restliche Antwort bleibt nutzbar.
    zeilen = parse_incidents(
        {
            "incidents": [
                {"incidentType": "card", "incidentClass": "yellow",
                 "time": -5, "isHome": True, "player": {"name": "Coach"}},
                {"incidentType": "goal", "incidentClass": "regular",
                 "time": 12, "isHome": True, "player": {"name": "X"}},
            ]
        },
        home_club_id=1,
        away_club_id=2,
        kandidaten={},
    )
    assert zeilen is not None and [z.typ for z in zeilen] == ["tor"]
    zeilen = parse_incidents(
        {
            "incidents": [
                {
                    "incidentType": "card",
                    "incidentClass": "voellig neu",
                    "time": 30,
                    "isHome": True,
                    "player": {"name": "X"},
                }
            ]
        },
        home_club_id=1,
        away_club_id=2,
        kandidaten={},
    )
    assert zeilen is not None and zeilen[0].karten_typ is None  # unbekannt, nie geraten


def test_parse_graph_points_defensiv():
    assert parse_graph_points({"graphPoints": "kaputt"}) is None
    assert parse_graph_points({"graphPoints": [{"minute": 1, "value": 500}]}) is None
    assert parse_graph_points({"graphPoints": []}) is None
    # Minute < 1 ist unplausibel: die Chart-Achse beginnt bei 1.
    assert parse_graph_points({"graphPoints": [{"minute": 0, "value": 5}]}) is None
    assert parse_graph_points(
        {"graphPoints": [{"minute": 45.5, "value": -20}]}
    ) == [(45.5, -20.0)]


def test_parse_graph_points_dedupliziert_doppelte_minuten():
    """Doppelte Minuten (erste gewinnt): (game_id, minute) muss eindeutig
    bleiben, sonst blockiert der kritische DQ-Duplikat-Check."""
    assert parse_graph_points(
        {
            "graphPoints": [
                {"minute": 10, "value": 5},
                {"minute": 10, "value": 7},
                {"minute": 11, "value": 3},
            ]
        }
    ) == [(10.0, 5.0), (11.0, 3.0)]


def test_parse_incidents_verwirft_zusatzminute_ueber_der_obergrenze():
    """addedTime ohne Obergrenze koennte 900-Minuten-Reihen erzeugen:
    minute + added > MAX_MINUTE verwirft den Zusatz (gezaehlt), die
    flache Minute bleibt; plausible Zusaetze bleiben unberuehrt."""
    counters: dict[str, int] = {}
    zeilen = parse_incidents(
        {
            "incidents": [
                {"incidentType": "goal", "incidentClass": "regular",
                 "time": 90, "addedTime": 810, "isHome": True,
                 "player": {"name": "X"}},
                {"incidentType": "goal", "incidentClass": "regular",
                 "time": 90, "addedTime": 4, "isHome": True,
                 "player": {"name": "X"}},
            ]
        },
        home_club_id=1,
        away_club_id=2,
        kandidaten={},
        counters=counters,
    )
    assert zeilen is not None
    assert [z.minute_added for z in zeilen] == [None, 4]
    assert counters["verworfene_zusatzminuten"] == 1


@pytest.mark.parametrize(
    "domain, fehler",
    [
        ({}, "Abschnitt 'game_events'"),
        ({"game_events": {"request_budget": -1}}, "Ganzzahl >= 0"),
        ({"game_events": {"request_budget": 40, "x": 1}}, "unbekannt"),
    ],
)
def test_validate_game_events_config_deutsche_fehler(domain, fehler):
    with pytest.raises(SnapshotError, match=fehler):
        validate_game_events_config(domain)


@pytest.mark.parametrize(
    "section, fehler",
    [
        ({}, "Abschnitt 'momentum'"),
        ({"momentum": {"fenster_minuten": 0, "glaettung_minuten": 3,
                       "gewichte": {"tor": 1, "karte": 1, "wechsel": 1}}},
         "Ganzzahl >= 1"),
        ({"momentum": {"fenster_minuten": 10, "glaettung_minuten": 3,
                       "gewichte": {"tor": 1, "karte": 1}}},
         "genau die Schluessel"),
        ({"momentum": {"fenster_minuten": 10, "glaettung_minuten": 3,
                       "gewichte": {"tor": -1, "karte": 1, "wechsel": 1}}},
         "Zahl >= 0"),
        ({"momentum": {"fenster_minuten": 10, "glaettung_minuten": 3,
                       "gewichte": {"tor": 1, "karte": 1, "wechsel": 1},
                       "extra": 1}},
         "unbekannt"),
        # Gerade Glaettung wuerde das zentrierte Fenster still schrumpfen.
        ({"momentum": {"fenster_minuten": 10, "glaettung_minuten": 4,
                       "gewichte": {"tor": 1, "karte": 1, "wechsel": 1}}},
         "ungerade"),
        # Alle Gewichte 0 hiesse: nie eine Momentum-Reihe.
        ({"momentum": {"fenster_minuten": 10, "glaettung_minuten": 3,
                       "gewichte": {"tor": 0, "karte": 0, "wechsel": 0}}},
         "mindestens ein Gewicht"),
    ],
)
def test_validate_momentum_config_deutsche_fehler(section, fehler):
    with pytest.raises(SnapshotError, match=fehler):
        validate_momentum_config(section)


def test_tm_duplikate_werden_verworfen(tmp_path, caplog):
    """Exakt identische TM-Zeilen je Spiel: eine bleibt, der Rest wird
    gezaehlt verworfen — synthetische event_ids wuerden die Duplikate
    sonst am DQ-Check vorbeischleusen."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    tor = (1001, 23, "Goals", 27, 501, ", shot, 1:0", None, None)
    _write_fixtures(data_dir, tm_rows=[tor, tor, tor])
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["duplikate"] == 2
    assert summary["event_zeilen"] == 1
    assert "Duplikate" in caplog.text


def test_ohne_spieler_register_entfaellt_die_anreicherung(tmp_path, caplog):
    """Spieler-Register nicht lesbar: die Sofascore-Anreicherung entfaellt
    komplett (Warnung, kein incidents-Request) — TM-Zeilen mit kanonischen
    player_ids werden nie durch Zeilen ohne Links ersetzt (AR-5)."""
    caplog.set_level(logging.WARNING, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    kaputt = data_dir / "raw" / "transfermarkt" / "players.csv.gz"
    kaputt.write_bytes(b"kein gzip")
    db = _staging_db(tmp_path)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert INCIDENTS_URL not in fetcher.calls
    assert summary["sofascore_spiele"] == 0
    assert "Anreicherung entfaellt" in caplog.text
    assert {r[12] for r in _rows(db, "stats.game_event", "event_id")} == {QUELLE_TM}


def test_anreicherung_mit_weniger_spieler_links_wird_verworfen(tmp_path, caplog):
    """Incidents, deren Namen sich nicht aufloesen lassen, ersetzen keine
    verlinkten TM-Zeilen: TM bleibt die Quelle, Zaehler
    anreicherung_verworfen zaehlt (AR-5)."""
    caplog.set_level(logging.INFO, logger="squadvector.snapshot")
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(tmp_path)
    fremd = {
        "incidents": [
            {"incidentType": "goal", "incidentClass": "regular", "time": 45,
             "isHome": True, "player": {"name": "Voellig Fremd"}},
        ]
    }
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: fremd,
            GRAPH_URL: FetchFehler("HTTP 404", status=404),
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["anreicherung_verworfen"] == 1
    assert summary["sofascore_spiele"] == 0
    assert "weniger Spieler-Links" in caplog.text
    assert {r[12] for r in _rows(db, "stats.game_event", "event_id")} == {QUELLE_TM}


def test_graph_greift_auch_bei_leerer_eigener_reihe(tmp_path):
    """Spiel MIT Events, aber ohne Heim/Auswaerts-Zuordnung (fremde
    club_ids): die eigene Reihe waere leer — der Graph liefert als
    Primaerquelle trotzdem eine Momentum-Reihe."""
    data_dir = tmp_path / "data"
    _write_fixtures(
        data_dir,
        tm_rows=[(1001, 23, "Goals", 999, 501, ", shot", None, None)],
    )
    db = _staging_db(tmp_path)
    graph = {"graphPoints": [{"minute": 1, "value": 10}]}
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: graph,
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["spiele_mit_events"] == 1
    assert summary["momentum_reihen_eigen"] == 0
    assert summary["momentum_reihen_graph"] == 1
    rows = _rows(db, "stats.game_momentum", "minute")
    assert [(r[1], r[2], r[3]) for r in rows] == [(1.0, 10.0, QUELLE_SOFASCORE)]
    # Die Timeline (heim NULL) bleibt trotzdem erhalten.
    assert len(_rows(db, "stats.game_event", "event_id")) == 1


def test_spiel_ohne_kickoff_wird_gezielt_und_backfillt(tmp_path):
    """Datenparitaet 2026-07-13: kickoff_utc ist kein Filter mehr — auch ein
    beendetes Spiel ohne Anstosszeit wird gemappt (Graph/incidents) und
    bekommt kickoff_utc aus dem Sofascore-startTimestamp; ESPN-Werte
    wuerden nie ueberschrieben (WHERE kickoff_utc IS NULL)."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    db = _staging_db(
        tmp_path,
        games=[
            [1001, "L1", 2025, "33. Matchday", "2026-05-09", 27, 15,
             "FC Bayern München", "Bayer 04 Leverkusen", None, "beendet"],
        ],
    )
    graph = {"graphPoints": [{"minute": 1, "value": 10}]}
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: FetchFehler("HTTP 404", status=404),
            GRAPH_URL: graph,
        }
    )
    summary = _run(db, data_dir, fetcher)
    assert summary["momentum_reihen_graph"] == 1
    assert summary["kickoff_backfill"] == 1
    con = duckdb.connect(str(db), read_only=True)
    try:
        kickoff = con.execute(
            "SELECT kickoff_utc FROM core.game WHERE game_id = 1001"
        ).fetchone()[0]
    finally:
        con.close()
    assert kickoff == datetime(2026, 5, 9, 13, 30)


def test_zweiter_lauf_nutzt_cache_ohne_requests(tmp_path):
    """Cache-first: der zweite Lauf (neue Staging-DB, gleiches DATA_DIR)
    kommt komplett ohne Netz-Requests aus, graph und incidents inklusive."""
    data_dir = tmp_path / "data"
    _write_fixtures(data_dir)
    fetcher = _Fetcher(
        {
            SEASONS_URL: SEASONS_PAYLOAD,
            EVENTS_URL: EVENTS_PAYLOAD,
            INCIDENTS_URL: INCIDENTS_PAYLOAD,
            GRAPH_URL: {"graphPoints": [{"minute": 1, "value": 10}]},
        }
    )
    _run(_staging_db(tmp_path / "lauf1"), data_dir, fetcher)
    zweiter = _Fetcher({})
    summary = _run(_staging_db(tmp_path / "lauf2"), data_dir, zweiter)
    assert zweiter.calls == []
    assert summary["requests"] == 0
    assert summary["sofascore_spiele"] == 1
    # Der Graph kommt im zweiten Lauf aus dem Cache und bleibt primaer.
    assert summary["graph_cache"] == 1
    assert summary["momentum_reihen_graph"] == 1
