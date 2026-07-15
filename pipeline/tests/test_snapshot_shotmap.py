"""Schussdaten-Phase (Story 10.3): Ingest, Pitch-Umrechnung, xG als R3,
Duplikat-Schluessel, Spieler-Bruecke und schussbasiertes Fallback-Momentum.

Netzfrei: die shotmap-Antwort kommt als JSON-Fixture ueber den injizierbaren
``fetch_json``-Parameter, no_network sichert das ab.
"""

from datetime import datetime, timezone

import duckdb
import pytest
import yaml
from snapshot_fixtures import GAME_EVENTS_SECTION_YAML, PLAYER_STATS_SECTION_YAML

from squadvector_pipeline.inventory.throttle import Throttle
from squadvector_pipeline.snapshot.match_stats import SOFASCORE_API, FetchFehler
from squadvector_pipeline.snapshot.shotmap import (
    SHOTMAP_QUELL_SKALA,
    run_shotmap_step,
    shot_pitch_koordinaten,
)
from squadvector_pipeline.snapshot.zuordnung import EventResolver, Zuordnung

pytestmark = pytest.mark.usefixtures("no_network")

CUTOFF = datetime(2026, 7, 15, 1, 30, tzinfo=timezone.utc)
EVENT_ID = 6001
GAME_ID = 600
SHOTMAP_URL = f"{SOFASCORE_API}/event/{EVENT_ID}/shotmap"

MOMENTUM = yaml.safe_load(GAME_EVENTS_SECTION_YAML)["momentum"]
SPALTEN_KLASSEN = yaml.safe_load(PLAYER_STATS_SECTION_YAML)["spalten_klassen"]
SOFASCORE = {
    "shotmap": {"request_budget": 50, "throttle_seconds": 1.0},
    "backfill": {
        "request_budget": 50,
        "throttle_seconds": 1.0,
        "abort_on_status": [403, 429],
        "max_fehler_serie": 10,
        "fenster": [],
    },
}
TOURNAMENTS = {"L1": 35}


def _shot(shot_id, *, heim, x, y, xg=None, time=30, situation="regular",
          body="right-foot", typ="goal", pid=None, xgot=None, goal=(100.0, 50.0),
          time_seconds=None):
    shot = {
        "id": shot_id,
        "isHome": heim,
        "time": time,
        "situation": situation,
        "bodyPart": body,
        "shotType": typ,
        "playerCoordinates": {"x": x, "y": y, "z": 0},
    }
    if goal is not None:
        shot["goalMouthCoordinates"] = {"x": goal[0], "y": goal[1], "z": 5}
    if xg is not None:
        shot["xg"] = xg
    if xgot is not None:
        shot["xgot"] = xgot
    if time_seconds is not None:
        shot["timeSeconds"] = time_seconds
    if pid is not None:
        shot["player"] = {"id": pid, "name": f"Spieler {pid}"}
    return shot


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


def _staging_db(tmp_path, *, season=2024, bridge=None, momentum_rows=None,
                rote_karte=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("core", "stats"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, competition_id VARCHAR, "
            "season BIGINT, date DATE, status VARCHAR)"
        )
        con.execute(
            "INSERT INTO core.game VALUES (?, 'L1', ?, DATE '2024-08-24', 'beendet')",
            [GAME_ID, season],
        )
        con.execute(
            "CREATE TABLE core.source_map_player (source VARCHAR, "
            "source_entity_id VARCHAR, canonical_id BIGINT, status VARCHAR, "
            "method VARCHAR, score DOUBLE)"
        )
        con.execute(
            "CREATE TABLE stats.player_match_stats (game_id BIGINT, "
            "player_id BIGINT, sofascore_player_id VARCHAR)"
        )
        for sofascore_id, canonical in (bridge or {}).items():
            con.execute(
                "INSERT INTO stats.player_match_stats VALUES (?, ?, ?)",
                [GAME_ID, canonical, str(sofascore_id)],
            )
        con.execute(
            "CREATE TABLE stats.game_event (game_id BIGINT, event_id VARCHAR, "
            "typ VARCHAR, periode BIGINT, minute BIGINT, minute_added BIGINT, "
            "karten_typ VARCHAR, heim BOOLEAN, club_id BIGINT, player_id BIGINT, "
            "assist_player_id BIGINT, player_in_id BIGINT, quelle VARCHAR, "
            "tor_art VARCHAR)"
        )
        if rote_karte is not None:
            con.execute(
                "INSERT INTO stats.game_event VALUES (?, 'e0', 'karte', 2, ?, NULL, "
                "'rot', ?, NULL, NULL, NULL, NULL, 'transfermarkt', NULL)",
                [GAME_ID, rote_karte[0], rote_karte[1]],
            )
        if momentum_rows is not None:
            con.execute(
                "CREATE TABLE stats.game_momentum (game_id BIGINT, minute DOUBLE, "
                "wert DOUBLE, datenbasis VARCHAR, quelle VARCHAR)"
            )
            for minute, wert, datenbasis in momentum_rows:
                con.execute(
                    "INSERT INTO stats.game_momentum VALUES (?, ?, ?, ?, 'sofascore')",
                    [GAME_ID, minute, wert, datenbasis],
                )
    finally:
        con.close()
    return db_path


def _resolver(data_dir):
    resolver = EventResolver(data_dir)
    resolver.zuordnungen[GAME_ID] = Zuordnung(event_id=EVENT_ID, score=0.99, method="fuzzy")
    return resolver


def _run(db_path, data_dir, fetcher, *, season=2024):
    return run_shotmap_step(
        db_path,
        data_dir,
        momentum_config=MOMENTUM,
        spalten_klassen=SPALTEN_KLASSEN,
        tournaments=TOURNAMENTS,
        cutoff=CUTOFF,
        sofascore=SOFASCORE,
        strip_fields={"lineups": ["missingPlayers"]},
        resolver=_resolver(data_dir),
        fetch_json=fetcher,
        throttle=Throttle(0),
    )


def _shots(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "SELECT shot_id, player_id, heim, minute, sekunde, xg, xgot, x, y, "
            "tor_y, tor_z, angriffsrichtung, datenbasis "
            "FROM stats.game_shot ORDER BY shot_id"
        ).fetchall()
    finally:
        con.close()


def _momentum(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "SELECT minute, wert, datenbasis, quelle FROM stats.game_momentum "
            "ORDER BY minute"
        ).fetchall()
    finally:
        con.close()


def test_shot_pitch_koordinaten_konvention():
    """Heim greift nach rechts (x -> 105), Auswaerts gespiegelt; die
    0..100-Quell-Skala mappt linear, Werte ausserhalb werden NULL."""
    assert SHOTMAP_QUELL_SKALA == 100.0
    assert shot_pitch_koordinaten(100.0, 50.0, heim=True) == (105.0, 34.0)
    assert shot_pitch_koordinaten(100.0, 50.0, heim=False) == (0.0, 34.0)
    assert shot_pitch_koordinaten(150.0, 50.0, heim=True) == (None, None)
    assert shot_pitch_koordinaten(None, 50.0, heim=True) == (None, None)


def test_ingest_pitch_und_r3_xg_saison(tmp_path):
    """xG-Saison: xg gesetzt (fehlend -> 0, R3), Koordinaten im Pitch-System,
    Sekunde aus timeSeconds, Spieler-Bruecke ueber player_match_stats."""
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path / "db", season=2024, bridge={"9001": 10})
    payload = {
        "shotmap": [
            _shot("s1", heim=True, x=90.0, y=50.0, xg=0.42, xgot=0.7,
                  time=30, pid=9001),
            # Schuss ohne xg-Feld in einer xG-Saison -> xg 0 (R3).
            _shot("s2", heim=False, x=90.0, y=50.0, xg=None, time=60, pid=8888),
        ]
    }
    summary = _run(db, data_dir, _Fetcher({SHOTMAP_URL: payload}), season=2024)
    assert summary["spiele_mit_schuessen"] == 1
    assert summary["schuss_zeilen"] == 2
    rows = _shots(db)
    s1 = rows[0]
    assert s1[1] == 10  # player_id ueber die Bruecke
    assert s1[5] == 0.42  # xg
    assert s1[12] == "mit-xg"
    assert s1[7] == 94.5 and s1[8] == 34.0  # 90/100*105, 50/100*68
    assert s1[11] == "rechts"
    # goalMouthCoordinates bleiben native (Torrahmen), KEIN Pitch-Transform:
    # tor_y = 50 (nicht 34.0 wie ein Pitch-y), tor_z = 5 (Hoehe) — H1.
    assert (s1[9], s1[10]) == (50.0, 5.0)
    s2 = rows[1]
    assert s2[5] == 0.0  # fehlendes xg -> gemessene 0 (R3)
    assert s2[1] is None  # 8888 nicht gebrueckt: kein Link (nie geraten)
    assert s2[11] == "links" and s2[7] == 10.5  # away gespiegelt: 105-94.5


def test_xg_freie_saison_setzt_xg_null_und_schuss_zahl(tmp_path):
    """xG-freie Saison (2021): xg NULL (R3), Datenbasis ohne-xg; die
    Fallback-Momentum-Reihe traegt schuss_zahl."""
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path / "db", season=2021)
    payload = {"shotmap": [_shot("s1", heim=True, x=80.0, y=40.0, xg=0.3, time=20)]}
    summary = _run(db, data_dir, _Fetcher({SHOTMAP_URL: payload}), season=2021)
    rows = _shots(db)
    assert rows[0][5] is None  # xg NULL in xG-freier Saison
    assert rows[0][12] == "ohne-xg"
    assert summary["momentum_fallback_reihen"] == 1
    assert {r[2] for r in _momentum(db)} == {"schuss_zahl"}


def test_implausibler_xg_wird_geklemmt_und_gezaehlt(tmp_path):
    """H4: ein negativer oder > 1 Roh-xg (malformter Payload) wird auf [0, 1]
    geklemmt und als Ausreisser gezaehlt — nie ungeprueft ins Schuss-Gewicht,
    nie das Impuls-Vorzeichen gekippt."""
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path / "db", season=2024)
    payload = {
        "shotmap": [
            _shot("s1", heim=True, x=90.0, y=50.0, xg=1.5, time=20),
            _shot("s2", heim=False, x=88.0, y=45.0, xg=-0.3, time=60),
        ]
    }
    summary = _run(db, data_dir, _Fetcher({SHOTMAP_URL: payload}), season=2024)
    rows = _shots(db)
    assert rows[0][5] == 1.0  # 1.5 -> 1.0
    assert rows[1][5] == 0.0  # -0.3 -> 0.0
    assert summary["xg_ausreisser"] == 2


def test_sekunde_nur_bei_konsistentem_timeseconds(tmp_path):
    """N3: die Sekunde stammt aus dem unabhaengigen timeSeconds und wird nur
    uebernommen, wenn timeSeconds // 60 zur flachen Minute passt; sonst NULL
    (nie ein gemischter Zeitpunkt aus widerspruechlichen Quellen)."""
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path / "db", season=2024)
    payload = {
        "shotmap": [
            # konsistent: time 30, timeSeconds 1815 -> 30 min 15 s.
            _shot("s1", heim=True, x=90.0, y=50.0, xg=0.4, time=30,
                  time_seconds=1815),
            # inkonsistent: time 60, timeSeconds 1815 (30:15) -> Sekunde NULL.
            _shot("s2", heim=False, x=88.0, y=45.0, xg=0.3, time=60,
                  time_seconds=1815),
        ]
    }
    _run(db, data_dir, _Fetcher({SHOTMAP_URL: payload}), season=2024)
    rows = _shots(db)
    assert rows[0][4] == 15  # konsistent: Sekunde uebernommen
    assert rows[1][4] is None  # inkonsistent: nie geraten


def test_duplikat_shot_id_keep_first(tmp_path):
    """Doppelte shot_id je Spiel: eine bleibt (keep first), der Schluessel
    (game_id, shot_id) bleibt eindeutig fuer den DQ-Duplikat-Check."""
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path / "db")
    payload = {
        "shotmap": [
            _shot("s1", heim=True, x=90.0, y=50.0, xg=0.4),
            _shot("s1", heim=True, x=10.0, y=10.0, xg=0.1),  # Duplikat
        ]
    }
    _run(db, data_dir, _Fetcher({SHOTMAP_URL: payload}))
    rows = _shots(db)
    assert len(rows) == 1 and rows[0][5] == 0.4  # erster gewinnt


def test_fallback_momentum_nur_ohne_quell_graph(tmp_path):
    """Quellwahl (AR-8): hat das Spiel schon eine Graph-Reihe, wird KEIN
    schussbasierter Fallback angehaengt; sonst schuss_xg."""
    data_dir = tmp_path / "data"
    payload = {"shotmap": [_shot("s1", heim=True, x=90.0, y=50.0, xg=0.5, time=20)]}
    # Spiel MIT Graph-Reihe: Fallback bleibt aus.
    db = _staging_db(
        tmp_path / "graph", momentum_rows=[(1.0, 10.0, "sofascore_graph")]
    )
    summary = _run(db, data_dir / "g", _Fetcher({SHOTMAP_URL: payload}))
    assert summary["momentum_fallback_reihen"] == 0
    assert {r[2] for r in _momentum(db)} == {"sofascore_graph"}
    # Spiel OHNE Graph-Reihe: Fallback schuss_xg.
    db2 = _staging_db(tmp_path / "kein_graph")
    summary2 = _run(db2, data_dir / "k", _Fetcher({SHOTMAP_URL: payload}))
    assert summary2["momentum_fallback_reihen"] == 1
    assert {r[2] for r in _momentum(db2)} == {"schuss_xg"}
    assert {r[3] for r in _momentum(db2)} == {"sofascore"}


def test_fallback_momentum_marker_liegen_im_zeitbereich(tmp_path):
    """Plausibilitaet: ein Schuss in der Nachspielzeit (Minute 94) verlaengert
    die schussbasierte Momentum-Reihe bis mindestens 94 (keine blinden
    Minuten fuer Marker)."""
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path / "db")
    payload = {
        "shotmap": [
            _shot("s1", heim=True, x=90.0, y=50.0, xg=0.5, time=23),
            _shot("s2", heim=False, x=88.0, y=45.0, xg=0.3, time=94),
        ]
    }
    _run(db, data_dir, _Fetcher({SHOTMAP_URL: payload}))
    minuten = [r[0] for r in _momentum(db)]
    assert max(minuten) >= 94.0 and min(minuten) == 1.0


def test_404_ueberspringt_ohne_fehler(tmp_path):
    """404 (kein Inhalt): das Spiel wird uebersprungen, keine Zeile, kein Bruch."""
    data_dir = tmp_path / "data"
    db = _staging_db(tmp_path / "db")
    summary = _run(
        db, data_dir,
        _Fetcher({SHOTMAP_URL: FetchFehler("HTTP 404", status=404)}),
    )
    assert summary["uebersprungen_404"] == 1
    assert _shots(db) == []
