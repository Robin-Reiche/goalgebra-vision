"""Tagesliste-Endpoint (Story 2.1): I/O-Matrix gegen eine Snapshot-Fixture."""

import json

import duckdb
from fastapi.testclient import TestClient

from squadvector_api.main import app

client = TestClient(app)

CUTOFF = "2026-07-12T03:00:00+00:00"
VERSION = "0001_20260712"


def _write_pointer(data_dir, version=VERSION):
    pointer = data_dir / "snapshots" / "active.json"
    pointer.parent.mkdir(parents=True, exist_ok=True)
    pointer.write_text(json.dumps({"version": version}), encoding="utf-8")


def _write_manifest(snap_dir, version=VERSION):
    manifest = {
        "snapshot_id": version,
        "schema_version": 1,
        "cutoff_utc": CUTOFF,
        "sources": [],
        "coverage": {"rows": 0, "combinations": 0, "voll": 0, "teilweise": 0, "fehlt": 0},
        "parameters": {"coverage": {"voll": 0.9, "teilweise": 0.3}},
    }
    (snap_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )


def _make_games_snapshot(
    data_dir,
    version=VERSION,
    with_games=True,
    with_new_columns=True,
    with_weather=True,
    with_match_stats=True,
    with_events=True,
    with_momentum=True,
    with_formations=True,
    with_lineups=True,
    legacy_events=False,
    legacy_momentum=False,
):
    """Fixture nach dem _make_snapshot-Muster, erweitert um Spieldaten.

    Berlin-Tag 2026-05-09 (CEST, UTC+2): ein beendetes und ein Mitternachts-
    Randspiel in L1, ein Live-Spiel in GB1, ein anstehendes TM-historisches
    Spiel ohne Anstosszeit in FR1 (unkonfiguriert) plus ein Spiel am
    2026-05-16 als juengster Spieltag. Fuer das Spieldetail (Story 2.2)
    kommen core.club (Stadion), sechs beendete Bayern-Leverkusen-Duelle
    (H2H/Form) und stats.game_weather dazu (``with_weather=False`` baut den
    Alt-Snapshot ohne Wetter-Tabelle). Story 2.3: stats.match_stats traegt
    fuer 1001 alle drei Perioden und fuer 4001 nur Gesamtwerte
    (``with_match_stats=False`` baut den Alt-Snapshot ohne die Tabelle).
    Story 2.4: core.player (inkl. Minimal-Zeile ohne Namen fuer 502),
    stats.game_event fuer 1001 (sofascore, echtes 45+2-Tupel) und 4001
    (transfermarkt, flache Minuten) plus stats.game_momentum fuer 1001
    (eigene-berechnung) und 8106 (sofascore-graph ohne Events);
    ``with_events=False``/``with_momentum=False`` bauen Alt-Snapshots ohne
    die jeweilige Tabelle. Story 2.5: core.game traegt Formationen fuer
    1001 (``with_formations=False`` baut den Alt-Snapshot ohne die zwei
    Spalten), stats.game_lineup traegt fuer 1001 Startelf (inkl. einer
    Restreihen-Zeile mit x/y NULL und einem Spieler ohne core.player-
    Eintrag), Bank (504 wird laut Event 1001_002 in Minute 78
    eingewechselt) und Kapitaene (``with_lineups=False`` baut den
    Alt-Snapshot ohne die Tabelle).
    """
    snap_dir = data_dir / "snapshots" / version
    (snap_dir / "models").mkdir(parents=True)
    con = duckdb.connect(str(snap_dir / "squadvector.duckdb"))
    try:
        for schema in ("core", "stats", "ml", "meta"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute("CREATE TABLE meta.parameters (key VARCHAR, value_json VARCHAR)")
        con.execute(
            "INSERT INTO meta.parameters VALUES "
            "('competitions', '{\"display_order\": [\"L1\", \"GB1\"]}')"
        )
        if not with_games:
            return snap_dir
        con.execute(
            "CREATE TABLE core.competition ("
            "code VARCHAR, name VARCHAR, country VARCHAR, sort_order BIGINT)"
        )
        con.execute(
            "INSERT INTO core.competition VALUES "
            "('L1', 'Bundesliga', 'Germany', 0), "
            "('GB1', 'Premier League', 'England', 1), "
            "('FR1', 'Ligue 1', 'France', NULL), "
            # Kuratierter Anzeigename aus display_names ("laliga" -> "LaLiga"):
            # die echte Pipeline schreibt genau diesen Namen ins Register.
            "('ES1', 'LaLiga', 'Spain', NULL)"
        )
        columns = (
            "game_id BIGINT, competition_id VARCHAR, season BIGINT, "
            "round VARCHAR, date DATE, home_club_id BIGINT, away_club_id BIGINT, "
            "home_club_name VARCHAR, away_club_name VARCHAR, competition_type VARCHAR"
        )
        if with_new_columns:
            columns += (
                ", home_goals BIGINT, away_goals BIGINT, kickoff_utc TIMESTAMP, "
                "status VARCHAR, minute_period BIGINT, minute BIGINT, "
                "minute_added BIGINT"
            )
        if with_new_columns and with_formations:
            # Formationen (Story 2.5): mit with_formations=False entsteht
            # der Alt-Snapshot ohne die zwei neuen Spalten.
            columns += ", home_formation VARCHAR, away_formation VARCHAR"
        con.execute(f"CREATE TABLE core.game ({columns})")
        if not with_new_columns:
            return snap_dir
        games_rows = [
            # Beendet, 15:30 Berlin; Formationen fuer den Aufstellungen-Slot.
            [1001, "L1", 2025, "33. Spieltag", "2026-05-09", 27, 15,
             "FC Bayern München", "Bayer 04 Leverkusen", "domestic_league",
             2, 1, "2026-05-09 13:30:00", "beendet", None, None, None,
             "4-2-3-1", "3-4-3"],
            # Berlin-Mitternachts-Rand: 22:30 UTC am 08.05. = 00:30 Berlin am 09.05.
            [1002, "L1", 2025, "33. Spieltag", "2026-05-08", 16, 24,
             "Borussia Dortmund", "VfB Stuttgart", "domestic_league",
             None, None, "2026-05-08 22:30:00", "anstehend", None, None, None,
             None, None],
            # Gegenprobe: 22:30 UTC am 09.05. = 00:30 Berlin am 10.05. — nicht im Tag.
            [1003, "L1", 2025, "34. Spieltag", "2026-05-09", 24, 16,
             "VfB Stuttgart", "Borussia Dortmund", "domestic_league",
             None, None, "2026-05-09 22:30:00", "anstehend", None, None, None,
             None, None],
            # Live mit Minuten-Tupel und aktuellem Spielstand.
            [2001, "GB1", 2025, "Matchday 36", "2026-05-09", 281, 31,
             "Manchester City", "Liverpool", "domestic_league",
             1, 0, "2026-05-09 14:00:00", "live", 2, 72, None, None, None],
            # TM-historisch ohne Anstosszeit (kickoff NULL, nie 00:00).
            [3001, "FR1", 2025, "Journée 33", "2026-05-09", 583, 162,
             "Paris Saint-Germain", "AS Monaco", "domestic_league",
             None, None, None, "anstehend", None, None, None, None, None],
            # Unkonfigurierter Wettbewerb fuer die Alphabet-Reihenfolge.
            [4001, "ES1", 2025, "Jornada 35", "2026-05-09", 418, 131,
             "Real Madrid", "FC Barcelona", "domestic_league",
             3, 3, "2026-05-09 19:00:00", "beendet", None, None, None,
             None, None],
            # Juengster Spieltag im Snapshot: 16.05. (Berlin).
            [9001, "L1", 2025, "34. Spieltag", "2026-05-16", 27, 15,
             "FC Bayern München", "Bayer 04 Leverkusen", "domestic_league",
             None, None, "2026-05-16 13:30:00", "anstehend", None, None, None,
             None, None],
            # Sechs beendete Duelle Bayern-Leverkusen (beide
            # Orientierungen) vor dem 09.05.2026: H2H nimmt die
            # juengsten 5, das aelteste (8101) faellt raus.
            [8101, "L1", 2023, "29. Spieltag", "2024-04-13", 15, 27,
             "Bayer 04 Leverkusen", "FC Bayern München", "domestic_league",
             0, 3, "2024-04-13 13:30:00", "beendet", None, None, None,
             None, None],
            [8102, "L1", 2024, "5. Spieltag", "2024-09-28", 27, 15,
             "FC Bayern München", "Bayer 04 Leverkusen", "domestic_league",
             1, 1, "2024-09-28 16:30:00", "beendet", None, None, None,
             None, None],
            [8103, "L1", 2024, "22. Spieltag", "2025-02-15", 15, 27,
             "Bayer 04 Leverkusen", "FC Bayern München", "domestic_league",
             0, 0, "2025-02-15 14:30:00", "beendet", None, None, None,
             None, None],
            [8104, "L1", 2024, "28. Spieltag", "2025-04-06", 27, 15,
             "FC Bayern München", "Bayer 04 Leverkusen", "domestic_league",
             2, 1, "2025-04-06 15:30:00", "beendet", None, None, None,
             None, None],
            [8105, "L1", 2025, "1. Spieltag", "2025-08-23", 15, 27,
             "Bayer 04 Leverkusen", "FC Bayern München", "domestic_league",
             2, 2, "2025-08-23 13:30:00", "beendet", None, None, None,
             None, None],
            [8106, "L1", 2025, "12. Spieltag", "2025-11-30", 27, 15,
             "FC Bayern München", "Bayer 04 Leverkusen", "domestic_league",
             4, 0, "2025-11-30 16:30:00", "beendet", None, None, None,
             None, None],
        ]
        if not with_formations:
            games_rows = [row[:17] for row in games_rows]
        platzhalter = ", ".join("?" for _ in games_rows[0])
        con.executemany(
            f"INSERT INTO core.game VALUES ({platzhalter})", games_rows
        )
        # Vereinsregister fuers Stadion im Spielkopf (LEFT JOIN, Story 2.2).
        con.execute(
            "CREATE TABLE core.club (club_id BIGINT, name VARCHAR, "
            "club_code VARCHAR, competition_id VARCHAR, stadium_name VARCHAR, "
            "last_season BIGINT)"
        )
        con.execute(
            "INSERT INTO core.club VALUES "
            "(27, 'FC Bayern München', 'fc-bayern-munchen', 'L1', 'Allianz Arena', 2025), "
            "(15, 'Bayer 04 Leverkusen', 'bayer-04-leverkusen', 'L1', 'BayArena', 2025), "
            "(281, 'Manchester City', 'manchester-city', 'GB1', 'Etihad Stadium', 2025)"
        )
        if with_weather:
            con.execute(
                "CREATE TABLE stats.game_weather (game_id BIGINT, "
                "temperatur_c DOUBLE, niederschlag_mm DOUBLE, "
                "wind_kmh DOUBLE, quelle VARCHAR)"
            )
            con.execute(
                "INSERT INTO stats.game_weather VALUES "
                # Voll gefuellt (beendetes Spiel des Berlin-Tags).
                "(1001, 14.2, 0.3, 11.5, 'open-meteo-archive'), "
                # Einzelwert fehlt: Temperatur NULL bleibt null (nie 0).
                "(1002, NULL, 0.0, 21.0, 'open-meteo-archive'), "
                # Alles NULL: verhaelt sich wie keine Zeile (wetter: null).
                "(4001, NULL, NULL, NULL, 'open-meteo-archive')"
            )
        # Spieler-Register (Story 2.4): Namen fuer die Event-Referenzen;
        # 502 ist der Backfill-Grenzfall — Minimal-Zeile (player_id, name
        # NULL) wie der Nachtrag sie schreibt, wenn der Name auch im vollen
        # Register fehlt. 799 fehlt komplett in core.player und deckt den
        # LEFT-JOIN-Miss ab (Referenz ohne Link bleibt in beiden Faellen
        # moeglich).
        con.execute(
            "CREATE TABLE core.player (player_id BIGINT, name VARCHAR, "
            "first_name VARCHAR, last_name VARCHAR, date_of_birth DATE, "
            "position VARCHAR, sub_position VARCHAR, current_club_id BIGINT, "
            "current_club_name VARCHAR, competition_id VARCHAR, "
            "country_of_citizenship VARCHAR, market_value_in_eur DOUBLE, "
            "last_season BIGINT, player_code VARCHAR)"
        )
        con.execute(
            "INSERT INTO core.player (player_id, name) VALUES "
            "(501, 'Harry Kane'), (502, NULL), (503, 'Jamal Musiala'), "
            "(504, 'Thomas Müller'), (601, 'Granit Xhaka'), "
            "(701, 'Kylian Mbappé')"
        )
        if with_events:
            # Story 10.3: game_event traegt tor_art (regular/elfmeter/eigentor);
            # legacy_events baut das Alt-Schema (ohne tor_art) fuer den
            # Kompatibilitaets-Test.
            tor_art_col = "" if legacy_events else ", tor_art VARCHAR"
            con.execute(
                "CREATE TABLE stats.game_event (game_id BIGINT, "
                "event_id VARCHAR, typ VARCHAR, periode BIGINT, "
                "minute BIGINT, minute_added BIGINT, karten_typ VARCHAR, "
                "heim BOOLEAN, club_id BIGINT, player_id BIGINT, "
                f"assist_player_id BIGINT, player_in_id BIGINT, quelle VARCHAR"
                f"{tor_art_col})"
            )
            # tor_art als zusaetzlicher Wert je Tor-Zeile (nur im neuen Schema).
            def _ev(base, tor_art):
                return base if legacy_events else base + [tor_art]

            rows = [
                # 1001 (sofascore): reguläres Tor mit Vorlage 45+2, Karte, Wechsel.
                (["1001_000", "tor", 1, 45, 2, None, True, 27, 501, 503, None,
                  "sofascore"], "regular"),
                (["1001_001", "karte", 2, 57, None, "gelb", False, 15, 601, None,
                  None, "sofascore"], None),
                (["1001_002", "wechsel", 2, 78, None, None, True, 27, 503, None,
                  504, "sofascore"], None),
                # 1001: Elfmetertor eines Spielers mit Minimal-Nachtrag (502,
                # name NULL, AR-5).
                (["1001_003", "tor", 2, 88, None, None, False, 15, 502, None,
                  None, "sofascore"], "elfmeter"),
                # 4001 (transfermarkt): Eigentor — zaehlt fuer Heim (club 418),
                # Schuetze 701 bleibt der player_id.
                (["4001_000", "tor", 1, 23, None, None, True, 418, 701, 799,
                  None, "transfermarkt"], "eigentor"),
                (["4001_001", "karte", 2, 90, None, "rot", False, 131, None,
                  None, None, "transfermarkt"], None),
            ]
            game_ids = [1001, 1001, 1001, 1001, 4001, 4001]
            spalten = 13 if legacy_events else 14
            platzhalter = ", ".join("?" for _ in range(spalten))
            con.executemany(
                f"INSERT INTO stats.game_event VALUES ({platzhalter})",
                [[gid, *_ev(base, art)] for gid, (base, art) in zip(game_ids, rows)],
            )
        if with_momentum:
            # Story 10.3: game_momentum traegt datenbasis (sofascore_graph/
            # schuss_xg/schuss_zahl) plus quelle (Herkunft). legacy_momentum
            # baut das Alt-Schema (nur quelle) fuer den Kompatibilitaets-Test.
            if legacy_momentum:
                con.execute(
                    "CREATE TABLE stats.game_momentum (game_id BIGINT, "
                    "minute DOUBLE, wert DOUBLE, quelle VARCHAR)"
                )
                con.execute(
                    "INSERT INTO stats.game_momentum VALUES "
                    "(1001, 1, 0, 'eigene-berechnung'), "
                    "(1001, 45, 60.5, 'eigene-berechnung'), "
                    "(1001, 90, -20, 'eigene-berechnung'), "
                    "(8106, 1, 5, 'sofascore'), (8106, 90.5, -35, 'sofascore')"
                )
            else:
                con.execute(
                    "CREATE TABLE stats.game_momentum (game_id BIGINT, "
                    "minute DOUBLE, wert DOUBLE, datenbasis VARCHAR, quelle VARCHAR)"
                )
                con.execute(
                    "INSERT INTO stats.game_momentum VALUES "
                    # 1001: schussbasierter Fallback (kein Graph), xG-Saison.
                    "(1001, 1, 0, 'schuss_xg', 'sofascore'), "
                    "(1001, 45, 60.5, 'schuss_xg', 'sofascore'), "
                    "(1001, 90, -20, 'schuss_xg', 'sofascore'), "
                    # 8106: Quell-Graph ohne Event-Zeilen (Marker leer).
                    "(8106, 1, 5, 'sofascore_graph', 'sofascore'), "
                    "(8106, 90.5, -35, 'sofascore_graph', 'sofascore')"
                )
        if with_lineups:
            con.execute(
                "CREATE TABLE stats.game_lineup (game_id BIGINT, "
                "player_id BIGINT, club_id BIGINT, heim BOOLEAN, "
                "typ VARCHAR, position_label VARCHAR, nummer BIGINT, "
                "kapitaen BOOLEAN, x DOUBLE, y DOUBLE, "
                "angriffsrichtung VARCHAR, quelle VARCHAR)"
            )
            con.execute(
                "INSERT INTO stats.game_lineup VALUES "
                # Heim-Startelf (verkuerzt): 510 ohne core.player-Eintrag im
                # Tor (LEFT-JOIN-Miss, Name bleibt null), Kane als Kapitaen.
                "(1001, 510, 27, TRUE, 'startelf', 'Goalkeeper', 1, FALSE, "
                "5.25, 34.0, 'rechts', 'transfermarkt'), "
                "(1001, 503, 27, TRUE, 'startelf', 'Attacking Midfield', 42, "
                "FALSE, 36.75, 22.67, 'rechts', 'transfermarkt'), "
                "(1001, 501, 27, TRUE, 'startelf', 'Centre-Forward', 9, "
                "TRUE, 47.25, 34.0, 'rechts', 'transfermarkt'), "
                # Restreihen-Fall: Startelf ohne ableitbare Koordinate
                "(1001, 512, 27, TRUE, 'startelf', 'Mystery Role', 30, "
                "FALSE, NULL, NULL, 'rechts', 'transfermarkt'), "
                # Heim-Bank: 504 wird laut Event 1001_002 in Minute 78
                # eingewechselt.
                "(1001, 504, 27, TRUE, 'bank', 'Attacking Midfield', 25, "
                "FALSE, NULL, NULL, 'rechts', 'transfermarkt'), "
                # Auswaerts: gespiegelte Koordinaten, Angriffsrichtung links.
                "(1001, 601, 15, FALSE, 'startelf', 'Defensive Midfield', "
                "34, TRUE, 78.75, 34.0, 'links', 'transfermarkt'), "
                # Auswaerts-Bank ohne Einwechslung: Minute bleibt NULL.
                "(1001, 610, 15, FALSE, 'bank', 'Centre-Forward', 40, "
                "FALSE, NULL, NULL, 'links', 'transfermarkt')"
            )
        if with_match_stats:
            con.execute(
                "CREATE TABLE stats.match_stats (game_id BIGINT, "
                "periode VARCHAR, "
                "ballbesitz_pct_heim DOUBLE, ballbesitz_pct_auswaerts DOUBLE, "
                "schuesse_heim BIGINT, schuesse_auswaerts BIGINT, "
                "schuesse_aufs_tor_heim BIGINT, "
                "schuesse_aufs_tor_auswaerts BIGINT, "
                "ecken_heim BIGINT, ecken_auswaerts BIGINT, "
                "fouls_heim BIGINT, fouls_auswaerts BIGINT, "
                "xg_heim DOUBLE, xg_auswaerts DOUBLE, "
                "xg_quelle VARCHAR, quelle VARCHAR)"
            )
            con.execute(
                "INSERT INTO stats.match_stats VALUES "
                # 1001: alle drei Perioden voll befuellt (inkl. xG).
                "(1001, 'gesamt', 55, 45, 14, 17, 5, 6, 5, 6, 11, 10, "
                "0.98, 1.37, 'sofascore', 'sofascore'), "
                "(1001, '1hz', 60, 40, 8, 7, 3, 2, 2, 3, 5, 4, "
                "0.55, 0.61, 'sofascore', 'sofascore'), "
                "(1001, '2hz', 50, 50, 6, 10, 2, 4, 3, 3, 6, 6, "
                "0.43, 0.76, 'sofascore', 'sofascore'), "
                # 4001: nur Gesamtwerte; Ecken beidseitig NULL (Kategorie
                # fehlt), Schuesse aufs Tor einseitig, kein xG.
                "(4001, 'gesamt', 62, 38, 9, 4, NULL, 1, NULL, NULL, "
                "12, 9, NULL, NULL, NULL, 'sofascore')"
            )
    finally:
        con.close()
    _write_manifest(snap_dir, version)
    return snap_dir


def _activate(data_dir, **kwargs):
    snap_dir = _make_games_snapshot(data_dir, **kwargs)
    if not (snap_dir / "manifest.json").exists():
        _write_manifest(snap_dir)
    _write_pointer(data_dir)
    return snap_dir


def test_day_with_games_groups_in_curated_order(isolated_data_dir):
    _activate(isolated_data_dir)
    response = client.get("/api/games?date=2026-05-09")
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["snapshot_id"] == VERSION
    assert body["data"]["datum"] == "2026-05-09"
    # Kuratiert (L1, GB1), danach Unkonfiguriertes alphabetisch (LaLiga < Ligue 1).
    assert [g["code"] for g in body["data"]["gruppen"]] == ["L1", "GB1", "ES1", "FR1"]
    l1 = body["data"]["gruppen"][0]
    assert l1["name"] == "Bundesliga"
    assert l1["country"] == "Germany"
    # Zeilen nach Anstosszeit: Mitternachts-Randspiel zuerst.
    assert [s["game_id"] for s in l1["spiele"]] == [1002, 1001]


def test_finished_row_carries_score_and_no_prediction_slot(isolated_data_dir):
    _activate(isolated_data_dir)
    body = client.get("/api/games?date=2026-05-09").json()
    rows = {s["game_id"]: s for g in body["data"]["gruppen"] for s in g["spiele"]}
    beendet = rows[1001]
    assert beendet["status"] == "beendet"
    assert (beendet["home_goals"], beendet["away_goals"]) == (2, 1)
    assert beendet["kickoff_utc"] == "2026-05-09T13:30:00+00:00"
    assert beendet["minute"] is None
    assert beendet["vorhersage"] is None  # Absence-Slot nur je anstehendem Spiel


def test_live_row_has_minute_tuple_from_snapshot(isolated_data_dir):
    _activate(isolated_data_dir)
    body = client.get("/api/games?date=2026-05-09").json()
    rows = {s["game_id"]: s for g in body["data"]["gruppen"] for s in g["spiele"]}
    live = rows[2001]
    assert live["status"] == "live"
    assert live["minute"] == {"period": 2, "minute": 72, "added": None}
    assert (live["home_goals"], live["away_goals"]) == (1, 0)


def test_pending_row_without_kickoff_has_prediction_absence(isolated_data_dir):
    _activate(isolated_data_dir)
    body = client.get("/api/games?date=2026-05-09").json()
    rows = {s["game_id"]: s for g in body["data"]["gruppen"] for s in g["spiele"]}
    anstehend = rows[3001]
    assert anstehend["kickoff_utc"] is None  # Zeile ohne Uhrzeit, nie 00:00
    assert anstehend["status"] == "anstehend"
    slot = anstehend["vorhersage"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "no_prediction"
    assert "Vorhersage" in slot["absence"]["erklaerung"]


def test_berlin_bucketing_excludes_next_day_kickoff(isolated_data_dir):
    _activate(isolated_data_dir)
    body = client.get("/api/games?date=2026-05-09").json()
    ids = {s["game_id"] for g in body["data"]["gruppen"] for s in g["spiele"]}
    assert 1002 in ids  # 22:30 UTC Vortag = 00:30 Berlin dieses Tages
    assert 1003 not in ids  # 22:30 UTC = 00:30 Berlin des Folgetages
    # Das Randspiel gehoert dafuer zum Folgetag.
    next_day = client.get("/api/games?date=2026-05-10").json()
    next_ids = {s["game_id"] for g in next_day["data"]["gruppen"] for s in g["spiele"]}
    assert next_ids == {1003}


def test_day_without_games_returns_juengster_spieltag(isolated_data_dir):
    _activate(isolated_data_dir)
    body = client.get("/api/games?date=2026-06-01").json()
    assert body["data"]["gruppen"] == []
    assert body["data"]["juengster_spieltag"] == "2026-05-16"


def test_invalid_date_is_422_problem_json(isolated_data_dir):
    _activate(isolated_data_dir)
    response = client.get("/api/games?date=2026-13-99")
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["detail"] == "Die Anfrage enthält ungültige Parameter."


def test_missing_date_is_422(isolated_data_dir):
    _activate(isolated_data_dir)
    response = client.get("/api/games")
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


def test_no_active_snapshot_is_defined_state(isolated_data_dir):
    response = client.get("/api/games?date=2026-05-09")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None
    assert body["meta"]["data_status"] == "Kein Snapshot aktiv"


def test_old_snapshot_without_game_tables_is_refused_german(isolated_data_dir):
    snap_dir = _make_games_snapshot(isolated_data_dir, with_games=False)
    _write_manifest(snap_dir)
    _write_pointer(isolated_data_dir)
    response = client.get("/api/games?date=2026-05-09")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None
    assert "trägt keine Spieldaten" in body["meta"]["data_status"]
    assert "squadvector-pipeline build" in body["meta"]["data_status"]
    assert "Catalog" not in body["meta"]["data_status"]


def test_old_snapshot_without_new_columns_is_refused_german(isolated_data_dir):
    snap_dir = _make_games_snapshot(isolated_data_dir, with_new_columns=False)
    _write_manifest(snap_dir)
    _write_pointer(isolated_data_dir)
    response = client.get("/api/games?date=2026-05-09")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert "trägt keine Spieldaten" in body["meta"]["data_status"]


def test_garbage_status_is_defined_state_not_500(isolated_data_dir):
    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute("UPDATE core.game SET status = 'unfug' WHERE game_id = 1001")
    finally:
        con.close()
    response = client.get("/api/games?date=2026-05-09")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None


def test_date_outside_supported_range_is_422(isolated_data_dir):
    """Extremdaten (0001-01-01) sind Verweigerung, nie OverflowError-500."""
    _activate(isolated_data_dir)
    for extrem in ("0001-01-01", "9999-12-31"):
        response = client.get(f"/api/games?date={extrem}")
        assert response.status_code == 422
        assert response.headers["content-type"].startswith(
            "application/problem+json"
        )
        assert "1900" in response.json()["detail"]


def test_dst_shortened_berlin_day_bucketing(isolated_data_dir):
    """DST-Beginn 2026-03-29: der Berlin-Tag hat 23 Stunden (23:00Z–22:00Z)."""
    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.executemany(
            "INSERT INTO core.game VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                # 21:30 UTC = 23:30 Berlin (CEST): noch im 29.03.
                [5001, "L1", 2025, "27. Spieltag", "2026-03-29", 27, 15,
                 "FC Bayern München", "Bayer 04 Leverkusen", "domestic_league",
                 None, None, "2026-03-29 21:30:00", "anstehend", None, None, None,
                 None, None],
                # 22:30 UTC = 00:30 Berlin am 30.03.: nicht mehr im Tag.
                [5002, "L1", 2025, "27. Spieltag", "2026-03-29", 24, 16,
                 "VfB Stuttgart", "Borussia Dortmund", "domestic_league",
                 None, None, "2026-03-29 22:30:00", "anstehend", None, None, None,
                 None, None],
            ],
        )
    finally:
        con.close()
    body = client.get("/api/games?date=2026-03-29").json()
    ids = {s["game_id"] for g in body["data"]["gruppen"] for s in g["spiele"]}
    assert 5001 in ids
    assert 5002 not in ids


def test_missing_competitions_parameter_falls_back_alphabetical(isolated_data_dir):
    """Ohne competitions-Parameter sortieren alle Gruppen alphabetisch."""
    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute("DELETE FROM meta.parameters WHERE key = 'competitions'")
    finally:
        con.close()
    body = client.get("/api/games?date=2026-05-09").json()
    # Alphabetisch nach Name: Bundesliga, LaLiga, Ligue 1, Premier League.
    assert [g["code"] for g in body["data"]["gruppen"]] == ["L1", "ES1", "FR1", "GB1"]


def test_null_competition_id_gets_defined_group(isolated_data_dir):
    """NULL-competition_id wird die Gruppe 'unbekannt', nie Kopfzeile 'None'."""
    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute(
            "INSERT INTO core.game VALUES (6001, NULL, 2025, NULL, '2026-05-09', "
            "1, 2, 'Heim', 'Gast', NULL, NULL, NULL, "
            "'2026-05-09 10:00:00', 'anstehend', NULL, NULL, NULL, NULL, NULL)"
        )
    finally:
        con.close()
    body = client.get("/api/games?date=2026-05-09").json()
    gruppen = {g["code"]: g for g in body["data"]["gruppen"]}
    assert "None" not in gruppen
    assert gruppen["unbekannt"]["name"] == "Unbekannter Wettbewerb"


def test_juengster_spieltag_ignores_fixtures_beyond_cutoff(isolated_data_dir):
    """Zukuenftige Fixtures (nach dem Stichtag) sind nie der juengste Spieltag."""
    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.executemany(
            "INSERT INTO core.game VALUES "
            "(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                # Fixture nach dem Stichtag (CUTOFF 2026-07-12): mit Anstosszeit ...
                [7001, "L1", 2026, "1. Spieltag", "2026-08-15", 27, 15,
                 "FC Bayern München", "Bayer 04 Leverkusen", "domestic_league",
                 None, None, "2026-08-15 13:30:00", "anstehend", None, None, None,
                 None, None],
                # ... und TM-historisch ohne Anstosszeit.
                [7002, "L1", 2026, "2. Spieltag", "2026-08-22", 24, 16,
                 "VfB Stuttgart", "Borussia Dortmund", "domestic_league",
                 None, None, None, "anstehend", None, None, None, None, None],
            ],
        )
    finally:
        con.close()
    body = client.get("/api/games?date=2026-06-01").json()
    assert body["data"]["juengster_spieltag"] == "2026-05-16"
