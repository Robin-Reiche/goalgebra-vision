"""Mapping-Ingest (AR-4/AR-5): Filter, reep-Regeln, ESPN-Cache, cache-first."""

import gzip
import json
import urllib.request
from datetime import date, datetime

import pytest
from snapshot_fixtures import MAPPING_CONFIG, _espn_event, espn_status, seed_mapping_raw

import polars as pl

from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.mapping import ingest as ingest_mod
from squadvector_pipeline.mapping.ingest import (
    _ensure_date,
    enrich_games,
    fetch_reep,
    fetch_transfermarkt,
    load_espn_cache,
    load_reep_players,
    load_reep_teams,
    load_tm_clubs,
    load_tm_competitions,
    load_tm_games,
    load_tm_players,
    run_ingest,
)

COMPETITIONS = list(MAPPING_CONFIG["register"]["competitions"])
MIN_SEASON = MAPPING_CONFIG["register"]["min_season"]


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    seed_mapping_raw(d)
    return d


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Netzfrei: jeder Download-Versuch in diesen Tests ist ein Fehler."""

    def boom(*args, **kwargs):
        raise AssertionError("Test hat versucht, das Netz zu erreichen")

    monkeypatch.setattr(urllib.request, "urlopen", boom)


def test_load_tm_players_filters_scope_and_selects_columns(data_dir):
    players = load_tm_players(
        data_dir / "raw" / "transfermarkt" / "players.csv.gz", COMPETITIONS, MIN_SEASON
    )
    assert players.get_column("player_id").to_list() == [10, 11]
    assert "competition_id" in players.columns
    assert str(players.get_column("date_of_birth")[0]) == "2003-02-26"


def test_load_tm_clubs_filters_target_competitions(data_dir):
    clubs = load_tm_clubs(
        data_dir / "raw" / "transfermarkt" / "clubs.csv.gz", COMPETITIONS
    )
    assert clubs.get_column("club_id").to_list() == [27, 15]  # MLS1-Club raus


def test_load_tm_games_filters_competition_and_season(data_dir):
    games = load_tm_games(
        data_dir / "raw" / "transfermarkt" / "games.csv.gz", COMPETITIONS, MIN_SEASON
    )
    assert games.get_column("game_id").to_list() == [500]  # MLS1 und 2019 raus
    # Fixture ohne goals-Spalten: NULL (unbekannt), nie 0.
    assert games.row(0, named=True)["home_goals"] is None


def test_load_tm_games_reads_historic_endstaende(tmp_path):
    path = tmp_path / "games.csv.gz"
    path.write_bytes(
        gzip.compress(
            b"game_id,competition_id,season,date,home_club_id,away_club_id,"
            b"home_club_goals,away_club_goals\n"
            b"500,L1,2024,2024-08-24,27,15,2,1\n"
            b"501,L1,2024,2024-08-25,15,27,,\n"  # leere Zellen bleiben NULL
        )
    )
    games = load_tm_games(path, COMPETITIONS, MIN_SEASON)
    by_id = {g["game_id"]: g for g in games.iter_rows(named=True)}
    assert (by_id[500]["home_goals"], by_id[500]["away_goals"]) == (2, 1)
    assert (by_id[501]["home_goals"], by_id[501]["away_goals"]) == (None, None)


def test_load_tm_competitions_scope_names_and_sort_order(data_dir):
    frame = load_tm_competitions(
        data_dir / "raw" / "transfermarkt" / "competitions.csv.gz",
        COMPETITIONS,
        display_order=["L1", "GB1"],
    )
    rows = {r["code"]: r for r in frame.iter_rows(named=True)}
    assert set(rows) == {"L1", "GB1"}  # MLS1 raus (Register-Scope)
    assert rows["L1"] == {
        "code": "L1",
        "name": "Bundesliga",
        "country": "Germany",
        "sort_order": 0,
    }
    assert rows["GB1"]["name"] == "Premier League"  # De-Slug der Quelle
    assert rows["GB1"]["sort_order"] == 1


def test_load_tm_competitions_unconfigured_has_null_sort_order(data_dir):
    frame = load_tm_competitions(
        data_dir / "raw" / "transfermarkt" / "competitions.csv.gz",
        COMPETITIONS,
        display_order=["L1"],
    )
    rows = {r["code"]: r for r in frame.iter_rows(named=True)}
    assert rows["GB1"]["sort_order"] is None  # alphabetisch dahinter (API)


def test_load_tm_players_missing_column_fails_german(data_dir, tmp_path):
    broken = tmp_path / "players.csv.gz"
    broken.write_bytes(gzip.compress(b"falsche_spalte\n1\n"))
    with pytest.raises(SnapshotError, match="erwartete Spalte"):
        load_tm_players(broken, COMPETITIONS, MIN_SEASON)


def test_load_reep_players_filters_type_player(data_dir):
    people = load_reep_players(data_dir / "raw" / "reep" / "people.csv")
    assert people.get_column("type").unique().to_list() == ["player"]
    assert "reep_p2" not in people.get_column("reep_id").to_list()  # Coach raus


def test_load_reep_players_type_filter_is_case_insensitive(tmp_path):
    path = tmp_path / "people.csv"
    path.write_text(
        "reep_id,type,name,date_of_birth,key_transfermarkt,key_espn\n"
        "reep_p1,Player,Jamal Musiala,2003-02-26,10,\n"
        "reep_p2,PLAYER ,Florian Wirtz,2003-05-03,11,\n"
        "reep_p3,,Ohne Typ,1999-01-01,12,\n",
        encoding="utf-8",
    )
    people = load_reep_players(path)
    assert people.get_column("reep_id").to_list() == ["reep_p1", "reep_p2"]


def test_load_reep_rows_without_reep_id_are_dropped(tmp_path):
    path = tmp_path / "teams.csv"
    path.write_text(
        "reep_id,name,country,stadium,key_transfermarkt,key_espn\n"
        ",Ohne ID,Germany,,27,\n"
        "reep_t1,Bayern Munich,Germany,Allianz Arena,27,132\n",
        encoding="utf-8",
    )
    teams = load_reep_teams(path)
    assert teams.get_column("reep_id").to_list() == ["reep_t1"]


def test_corrupt_gz_invalidates_cache_with_german_hint(tmp_path):
    path = tmp_path / "players.csv.gz"
    path.write_bytes(b"kein gzip")
    meta = tmp_path / "players.csv.gz.meta.json"
    meta.write_text("{}", encoding="utf-8")
    with pytest.raises(SnapshotError, match="erneut bauen laedt frisch"):
        load_tm_players(path, COMPETITIONS, MIN_SEASON)
    assert not path.exists()  # Cache invalidiert: naechster Lauf laedt frisch
    assert not meta.exists()


def test_truncated_gz_stream_is_snapshot_error(tmp_path):
    intact = gzip.compress(b"player_id,name\n10,Jamal Musiala\n")
    path = tmp_path / "players.csv.gz"
    path.write_bytes(intact[:-5])  # abgeschnittener Download
    with pytest.raises(SnapshotError, match=r"players\.csv\.gz"):
        load_tm_players(path, COMPETITIONS, MIN_SEASON)
    assert not path.exists()


def test_empty_csv_payload_is_snapshot_error(tmp_path):
    path = tmp_path / "players.csv.gz"
    path.write_bytes(gzip.compress(b""))  # leere Datei: polars NoDataError
    with pytest.raises(SnapshotError, match=r"players\.csv\.gz"):
        load_tm_players(path, COMPETITIONS, MIN_SEASON)
    assert not path.exists()


def test_unreadable_reep_csv_is_snapshot_error(tmp_path):
    path = tmp_path / "people.csv"  # Datei fehlt (OSError)
    with pytest.raises(SnapshotError, match="nicht lesbar"):
        load_reep_players(path)


def test_type_drift_in_filter_columns_is_tolerated(tmp_path):
    # last_season kommt als String mit Ausreisser-Wert: cast(strict=False)
    # statt Vergleichs-Crash, die kaputte Zeile faellt aus dem Scope.
    path = tmp_path / "players.csv.gz"
    path.write_bytes(
        gzip.compress(
            b"player_id,name,current_club_domestic_competition_id,last_season\n"
            b'10,Jamal Musiala,L1,"2024"\n'
            b"11,Kaputte Zeile,L1,unbekannt\n"
        )
    )
    players = load_tm_players(path, COMPETITIONS, MIN_SEASON)
    assert players.get_column("player_id").to_list() == [10]


def test_empty_register_after_filter_is_snapshot_error(tmp_path):
    path = tmp_path / "players.csv.gz"
    path.write_bytes(
        gzip.compress(
            b"player_id,name,current_club_domestic_competition_id,last_season\n"
            b"13,Andere Liga,MLS1,2024\n"
        )
    )
    with pytest.raises(SnapshotError, match="Quell-Schema"):
        load_tm_players(path, COMPETITIONS, MIN_SEASON)


def test_duplicate_register_rows_increment_counter(tmp_path):
    path = tmp_path / "clubs.csv.gz"
    path.write_bytes(
        gzip.compress(
            b"club_id,name,domestic_competition_id\n"
            b"27,FC Bayern,L1\n"
            b"27,FC Bayern Duplikat,L1\n"
            b"15,Bayer 04 Leverkusen,L1\n"
        )
    )
    duplicates: dict[str, int] = {}
    clubs = load_tm_clubs(path, COMPETITIONS, duplicates)
    assert clubs.get_column("club_id").to_list() == [27, 15]  # keep first
    assert duplicates == {"club": 1}


def test_load_espn_cache_dedupes_teams_and_games(data_dir):
    teams, games = load_espn_cache(data_dir)
    assert teams.height == 2
    assert games.height == 1
    game = games.row(0, named=True)
    assert str(game["date"]) == "2024-08-24"
    assert game["home_source_entity_id"] == "132"
    # Kickoff mit Zeitanteil (UTC), Status-Felder ohne status-Objekt NULL.
    assert game["kickoff_utc"] == datetime(2024, 8, 24, 16, 30)
    assert game["status_name"] is None
    assert game["home_score"] is None


def test_load_espn_cache_extracts_status_clock_and_scores(tmp_path):
    d = tmp_path / "data"
    _write_espn_schedule(
        d,
        {
            "events": [
                _espn_event(
                    "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "Leverkusen",
                    status=espn_status(
                        "STATUS_SECOND_HALF", "in", False,
                        display_clock="45'+2'", period=1,
                    ),
                    home_score=1, away_score=0,
                ),
            ]
        },
    )
    _, games = load_espn_cache(d)
    game = games.row(0, named=True)
    assert game["status_name"] == "STATUS_SECOND_HALF"
    assert game["status_state"] == "in"
    assert game["status_completed"] is False
    assert game["display_clock"] == "45'+2'"
    assert game["period"] == 1
    assert (game["home_score"], game["away_score"]) == (1, 0)


def test_load_espn_cache_date_only_kickoff_stays_null(tmp_path):
    d = tmp_path / "data"
    _write_espn_schedule(
        d,
        {"events": [_espn_event("900", "2024-08-24", "132", "Bayern", "131", "B04")]},
    )
    _, games = load_espn_cache(d)
    game = games.row(0, named=True)
    assert str(game["date"]) == "2024-08-24"
    assert game["kickoff_utc"] is None  # nie 00:00 aus reinem Datum


def test_load_espn_cache_missing_dir_is_empty_not_error(tmp_path):
    teams, games = load_espn_cache(tmp_path / "leer")
    assert teams.height == 0 and games.height == 0


def _write_espn_schedule(data_dir, payload) -> None:
    espn_dir = data_dir / "raw" / "data" / "ESPN"
    espn_dir.mkdir(parents=True, exist_ok=True)
    (espn_dir / "Schedule_ger.1_20240824.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )


def test_load_espn_cache_parses_multiple_date_variants(tmp_path):
    d = tmp_path / "data"
    _write_espn_schedule(
        d,
        {
            "events": [
                {
                    "id": "900",
                    "date": "2024-08-24T16:30:00Z",  # Sekunden-Variante
                    "competitions": [{"competitors": []}],
                },
                {
                    "id": "901",
                    "date": "2024-08-25T16:30+00:00",  # Offset-Variante
                    "competitions": [{"competitors": []}],
                },
                {
                    "id": "902",
                    "date": "kein datum",  # unparsebar: None plus Logzeile
                    "competitions": [{"competitors": []}],
                },
            ]
        },
    )
    _, games = load_espn_cache(d)
    by_id = {g["source_entity_id"]: g for g in games.iter_rows(named=True)}
    assert str(by_id["900"]["date"]) == "2024-08-24"
    assert str(by_id["901"]["date"]) == "2024-08-25"
    assert by_id["902"]["date"] is None


def test_load_espn_cache_broken_structure_is_snapshot_error(tmp_path):
    d = tmp_path / "data"
    # competitions ist ein String statt einer Objekt-Liste: Struktur-Drift.
    _write_espn_schedule(d, {"events": [{"id": "900", "competitions": ["kaputt"]}]})
    with pytest.raises(SnapshotError, match="unerwartete Struktur"):
        load_espn_cache(d)


def test_load_espn_cache_non_object_root_is_snapshot_error(tmp_path):
    d = tmp_path / "data"
    _write_espn_schedule(d, ["kein", "objekt"])
    with pytest.raises(SnapshotError, match="unerwartete Struktur"):
        load_espn_cache(d)


def test_fetch_is_cache_first_no_requests(data_dir):
    # Dateien liegen schon da: kein urlopen (no_network wuerde crashen).
    _, tm_infos = fetch_transfermarkt(data_dir)
    _, reep_infos = fetch_reep(data_dir)
    assert all(info.requests == 0 for info in [*tm_infos, *reep_infos])


def test_fetch_transfermarkt_reuses_probe_copy(tmp_path, monkeypatch):
    # Nur die Probe-Kopie von games.csv.gz liegt vor: sie wird uebernommen,
    # players/clubs werden (gemockt) geladen — je Datei genau 1 Request.
    d = tmp_path / "data"
    seed_mapping_raw(d)
    tm = d / "raw" / "transfermarkt"
    probe = tm / "probe"
    probe.mkdir(parents=True)
    (tm / "games.csv.gz").rename(probe / "games.csv.gz")
    (tm / "players.csv.gz").unlink()
    (tm / "clubs.csv.gz").unlink()

    calls: list[str] = []

    class FakeResponse:
        headers = {"Last-Modified": "Sun, 28 Jun 2026 00:00:00 GMT"}

        def __init__(self, url):
            self.url = url

        def read(self):
            import gzip

            return gzip.compress(b"leer\n")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=0):
        calls.append(request.full_url)
        return FakeResponse(request.full_url)

    monkeypatch.setattr(ingest_mod.urllib.request, "urlopen", fake_urlopen)
    paths, infos = fetch_transfermarkt(d)
    assert (tm / "games.csv.gz").exists()
    assert len(calls) == 2  # players + clubs, games kam aus der Probe-Kopie
    by_name = {info.datei: info for info in infos}
    assert by_name["games.csv.gz"].requests == 0
    assert by_name["players.csv.gz"].requests == 1
    assert by_name["players.csv.gz"].stand == "Sun, 28 Jun 2026 00:00:00 GMT"


def test_download_failure_raises_german_snapshot_error(tmp_path, monkeypatch):
    d = tmp_path / "data"
    (d / "raw").mkdir(parents=True)

    def fail(*args, **kwargs):
        raise OSError("Netz weg")

    monkeypatch.setattr(ingest_mod.urllib.request, "urlopen", fail)
    with pytest.raises(SnapshotError, match="Download.*fehlgeschlagen"):
        fetch_transfermarkt(d)


def test_run_ingest_full_result(data_dir):
    result = run_ingest(data_dir, MAPPING_CONFIG, display_order=["L1", "GB1"])
    assert result.players.height == 2
    assert result.clubs.height == 2
    assert result.games.height == 1
    assert result.competitions.height == 2  # L1 + GB1, MLS1 raus
    assert result.reep_players.height == 2  # Coach gefiltert
    assert result.reep_teams.height == 2
    assert result.espn_teams.height == 2
    assert result.espn_games.height == 1
    assert len(result.raw_files) == 6  # 4x TM + 2x reep
    # Duplikat-Transparenz: sauberer Bestand weist 0 je Register-Tabelle aus.
    assert result.duplicates == {"player": 0, "club": 0, "game": 0, "competition": 0}


# --- Spiel-Anreicherung (Story 2.1): Status/Kickoff/Score/Minute -------------


def _tm_games_frame(rows):
    import polars as pl

    schema = {
        "game_id": pl.Int64,
        "date": pl.Date,
        "home_goals": pl.Int64,
        "away_goals": pl.Int64,
    }
    return pl.DataFrame(rows, schema=schema)


def _espn_frame(data_dir, payload):
    _write_espn_schedule(data_dir, payload)
    _, games = load_espn_cache(data_dir)
    return games


def test_enrich_tm_endstand_is_beendet_without_espn(tmp_path):
    import polars as pl
    from datetime import date

    games = _tm_games_frame(
        [
            {"game_id": 500, "date": date(2024, 8, 24), "home_goals": 2, "away_goals": 1},
            {"game_id": 501, "date": date(2026, 8, 1), "home_goals": None, "away_goals": None},
        ]
    )
    enriched = enrich_games(games, pl.DataFrame(), {})
    by_id = {g["game_id"]: g for g in enriched.iter_rows(named=True)}
    assert by_id[500]["status"] == "beendet"
    # TM-historisch: kein Kickoff bekannt -> NULL, nie 00:00.
    assert by_id[500]["kickoff_utc"] is None
    # Anpfiff vor dem Stichtag ohne Daten: anstehend, nie faelschlich live.
    assert by_id[501]["status"] == "anstehend"
    assert by_id[501]["home_goals"] is None


def test_enrich_live_game_gets_minute_tuple_and_current_score(tmp_path):
    from datetime import date

    games = _tm_games_frame(
        [{"game_id": 500, "date": date(2024, 8, 24), "home_goals": None, "away_goals": None}]
    )
    espn = _espn_frame(
        tmp_path / "data",
        {
            "events": [
                _espn_event(
                    "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                    status=espn_status(
                        "STATUS_FIRST_HALF", "in", False,
                        display_clock="45'+2'", period=1,
                    ),
                    home_score=1, away_score=0,
                )
            ]
        },
    )
    enriched = enrich_games(games, espn, {500: "900"})
    row = enriched.row(0, named=True)
    assert row["status"] == "live"
    assert (row["minute_period"], row["minute"], row["minute_added"]) == (1, 45, 2)
    assert (row["home_goals"], row["away_goals"]) == (1, 0)
    assert row["kickoff_utc"] == datetime(2024, 8, 24, 16, 30)


def test_enrich_espn_end_status_fills_endstand(tmp_path):
    from datetime import date

    games = _tm_games_frame(
        [{"game_id": 500, "date": date(2024, 8, 24), "home_goals": None, "away_goals": None}]
    )
    espn = _espn_frame(
        tmp_path / "data",
        {
            "events": [
                _espn_event(
                    "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                    status=espn_status(
                        "STATUS_FULL_TIME", "post", True,
                        display_clock="90'+6'", period=2,
                    ),
                    home_score=2, away_score=2,
                )
            ]
        },
    )
    enriched = enrich_games(games, espn, {500: "900"})
    row = enriched.row(0, named=True)
    assert row["status"] == "beendet"
    assert (row["home_goals"], row["away_goals"]) == (2, 2)
    # Minuten-Tupel nur bei live: fuer beendete Spiele NULL.
    assert (row["minute_period"], row["minute"], row["minute_added"]) == (None, None, None)


def test_enrich_scheduled_placeholder_scores_are_never_ingested(tmp_path):
    from datetime import date

    games = _tm_games_frame(
        [{"game_id": 500, "date": date(2026, 8, 1), "home_goals": None, "away_goals": None}]
    )
    espn = _espn_frame(
        tmp_path / "data",
        {
            "events": [
                _espn_event(
                    "900", "2026-08-01T16:30Z", "132", "Bayern", "131", "B04",
                    status=espn_status("STATUS_SCHEDULED", "pre", False),
                    home_score=0, away_score=0,  # Platzhalter-Nullen der Quelle
                )
            ]
        },
    )
    enriched = enrich_games(games, espn, {500: "900"})
    row = enriched.row(0, named=True)
    assert row["status"] == "anstehend"
    assert (row["home_goals"], row["away_goals"]) == (None, None)  # nie 0
    assert row["kickoff_utc"] == datetime(2026, 8, 1, 16, 30)


def test_enrich_special_status_is_never_live(tmp_path):
    from datetime import date

    games = _tm_games_frame(
        [{"game_id": 500, "date": date(2024, 8, 24), "home_goals": None, "away_goals": None}]
    )
    espn = _espn_frame(
        tmp_path / "data",
        {
            "events": [
                _espn_event(
                    "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                    status=espn_status(
                        "STATUS_ABANDONED", "in", False, display_clock="63'", period=2
                    ),
                    home_score=1, away_score=0,
                )
            ]
        },
    )
    enriched = enrich_games(games, espn, {500: "900"})
    row = enriched.row(0, named=True)
    assert row["status"] == "anstehend"  # Sonderausgang: nie live
    assert (row["home_goals"], row["away_goals"]) == (None, None)


def _write_espn_schedules(data_dir, payload_by_filename) -> None:
    """Mehrere Schedule-Dateien fuer Duplikat-Faelle (sorted()-Reihenfolge)."""
    espn_dir = data_dir / "raw" / "data" / "ESPN"
    espn_dir.mkdir(parents=True, exist_ok=True)
    for filename, payload in payload_by_filename.items():
        (espn_dir / filename).write_text(json.dumps(payload), encoding="utf-8")


def test_load_espn_cache_duplicate_prefers_advanced_state(tmp_path):
    """Dasselbe Event in zwei Dateien: der fortgeschrittenste Stand gewinnt."""
    d = tmp_path / "data"
    _write_espn_schedules(
        d,
        {
            # Aeltere Datei: live-Zwischenstand.
            "Schedule_ger.1_20240824.json": {
                "events": [
                    _espn_event(
                        "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                        status=espn_status("STATUS_SECOND_HALF", "in", False),
                        home_score=1, away_score=0,
                    )
                ]
            },
            # Juengere Datei: Endstand.
            "Schedule_ger.1_20240831.json": {
                "events": [
                    _espn_event(
                        "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                        status=espn_status("STATUS_FULL_TIME", "post", True),
                        home_score=2, away_score=1,
                    )
                ]
            },
        },
    )
    _, games = load_espn_cache(d)
    assert games.height == 1
    game = games.row(0, named=True)
    assert game["status_state"] == "post"
    assert (game["home_score"], game["away_score"]) == (2, 1)


def test_load_espn_cache_duplicate_never_downgrades_state(tmp_path):
    """Rueckschritt (post -> pre in spaeterer Datei) wird verworfen."""
    d = tmp_path / "data"
    _write_espn_schedules(
        d,
        {
            "Schedule_ger.1_20240824.json": {
                "events": [
                    _espn_event(
                        "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                        status=espn_status("STATUS_FULL_TIME", "post", True),
                        home_score=2, away_score=1,
                    )
                ]
            },
            "Schedule_ger.1_20240831.json": {
                "events": [
                    _espn_event(
                        "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                        status=espn_status("STATUS_SCHEDULED", "pre", False),
                    )
                ]
            },
        },
    )
    _, games = load_espn_cache(d)
    game = games.row(0, named=True)
    assert game["status_state"] == "post"
    assert (game["home_score"], game["away_score"]) == (2, 1)


def test_load_espn_cache_completed_string_is_null(tmp_path):
    """completed als String ("false" waere truthy) wird NULL, nie True."""
    d = tmp_path / "data"
    _write_espn_schedule(
        d,
        {
            "events": [
                _espn_event(
                    "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                    status=espn_status("STATUS_FULL_TIME", "post", "false"),
                )
            ]
        },
    )
    _, games = load_espn_cache(d)
    assert games.row(0, named=True)["status_completed"] is None


def test_load_espn_cache_period_rejects_bool_and_accepts_float(tmp_path):
    """Periode: bool ist kein int, integrale Floats/Strings sind tolerierbar."""
    d = tmp_path / "data"
    _write_espn_schedules(
        d,
        {
            "Schedule_ger.1_20240824.json": {
                "events": [
                    _espn_event(
                        "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                        status=espn_status("STATUS_FIRST_HALF", "in", False, period=True),
                    ),
                    _espn_event(
                        "901", "2024-08-24T18:30Z", "133", "BVB", "134", "VfB",
                        status=espn_status("STATUS_SECOND_HALF", "in", False, period=2.0),
                    ),
                ]
            }
        },
    )
    _, games = load_espn_cache(d)
    rows = {r["source_entity_id"]: r for r in games.iter_rows(named=True)}
    assert rows["900"]["period"] is None
    assert rows["901"]["period"] == 2


def test_load_espn_cache_absurd_score_is_null(tmp_path):
    """Unfug-Scores ("1e300") werden NULL statt Int64-Ueberlauf im Frame-Bau."""
    d = tmp_path / "data"
    _write_espn_schedule(
        d,
        {
            "events": [
                _espn_event(
                    "900", "2024-08-24T16:30Z", "132", "Bayern", "131", "B04",
                    status=espn_status("STATUS_FULL_TIME", "post", True),
                    home_score="1e300", away_score=1,
                )
            ]
        },
    )
    _, games = load_espn_cache(d)
    game = games.row(0, named=True)
    assert game["home_score"] is None
    assert game["away_score"] == 1


def test_load_tm_competitions_display_names_override(data_dir):
    """display_names uebersteuert die De-Slug-Anzeige je Code."""
    frame = load_tm_competitions(
        data_dir / "raw" / "transfermarkt" / "competitions.csv.gz",
        COMPETITIONS,
        display_order=["L1"],
        display_names={"GB1": "Premier League (England)"},
    )
    rows = {r["code"]: r for r in frame.iter_rows(named=True)}
    assert rows["GB1"]["name"] == "Premier League (England)"
    assert rows["L1"]["name"] == "Bundesliga"  # ohne Override bleibt De-Slug


# --- Geburtsdatum-Fix (Story 10.2) -------------------------------------------


def test_ensure_date_datetime_pfad_wird_datum_nicht_null():
    """try_parse_dates kann date_of_birth als Datetime erkennen: der Fix castet
    direkt auf Date, statt ueber cast(Utf8).str.to_date alles zu NULL zu machen."""
    frame = pl.DataFrame(
        {"date_of_birth": [datetime(1987, 6, 24, 0, 0, 0)]},
        schema={"date_of_birth": pl.Datetime(time_unit="us")},
    )
    out = _ensure_date(frame, "date_of_birth")
    assert out.schema["date_of_birth"] == pl.Date
    assert str(out.get_column("date_of_birth")[0]) == "1987-06-24"  # nicht NULL


def test_ensure_date_string_pfad_wird_datum():
    frame = pl.DataFrame({"date_of_birth": ["1987-06-24"]}, schema={"date_of_birth": pl.Utf8})
    out = _ensure_date(frame, "date_of_birth")
    assert out.schema["date_of_birth"] == pl.Date
    assert str(out.get_column("date_of_birth")[0]) == "1987-06-24"


def test_ensure_date_bereits_date_bleibt():
    frame = pl.DataFrame({"date_of_birth": [date(1987, 6, 24)]}, schema={"date_of_birth": pl.Date})
    out = _ensure_date(frame, "date_of_birth")
    assert str(out.get_column("date_of_birth")[0]) == "1987-06-24"


def test_load_tm_players_datetime_geburtsdatum_gefuellt(tmp_path):
    """Integrationspfad: date_of_birth mit Zeitanteil (Datetime-Inferenz) bleibt
    nach dem Ingest gefuellt statt NULL (der Bug: 0 von 7.989 gefuellt)."""
    path = tmp_path / "players.csv.gz"
    path.write_bytes(
        gzip.compress(
            b"player_id,name,current_club_domestic_competition_id,last_season,"
            b"date_of_birth,height_in_cm,foot\n"
            b"10,Jamal Musiala,L1,2024,1987-06-24 00:00:00,180,right\n"
        )
    )
    players = load_tm_players(path, COMPETITIONS, MIN_SEASON)
    row = players.row(0, named=True)
    assert str(row["date_of_birth"]) == "1987-06-24"
    assert row["height_in_cm"] == 180
    assert row["foot"] == "right"


def test_load_tm_players_height_und_foot_default_null(data_dir):
    """Fehlen height/foot in der Quelle, bleiben sie NULL (nie 0/leer)."""
    players = load_tm_players(
        data_dir / "raw" / "transfermarkt" / "players.csv.gz", COMPETITIONS, MIN_SEASON
    )
    row = players.row(0, named=True)
    assert row["height_in_cm"] is None and row["foot"] is None


def test_load_reep_players_liest_key_sofascore(data_dir):
    frame = load_reep_players(data_dir / "raw" / "reep" / "people.csv")
    by_id = {r["reep_id"]: r for r in frame.iter_rows(named=True)}
    assert by_id["reep_p1"]["key_sofascore"] == "934099"


def test_load_reep_players_toleriert_fehlendes_key_sofascore(tmp_path):
    """Ein aelterer reep-Spiegel ohne key_sofascore bricht den Ingest nicht."""
    path = tmp_path / "people.csv"
    path.write_text(
        "reep_id,type,name,date_of_birth,key_transfermarkt,key_espn\n"
        "reep_p1,player,Jamal Musiala,2003-02-26,10,\n",
        encoding="utf-8",
    )
    frame = load_reep_players(path)
    assert "key_sofascore" in frame.columns
    assert frame.row(0, named=True)["key_sofascore"] is None
