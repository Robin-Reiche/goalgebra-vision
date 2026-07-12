"""Mapping-Ingest (AR-4/AR-5): Filter, reep-Regeln, ESPN-Cache, cache-first."""

import gzip
import json
import urllib.request

import pytest
from conftest import MAPPING_CONFIG, seed_mapping_raw

from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.mapping import ingest as ingest_mod
from squadvector_pipeline.mapping.ingest import (
    fetch_reep,
    fetch_transfermarkt,
    load_espn_cache,
    load_reep_players,
    load_reep_teams,
    load_tm_clubs,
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
    result = run_ingest(data_dir, MAPPING_CONFIG)
    assert result.players.height == 2
    assert result.clubs.height == 2
    assert result.games.height == 1
    assert result.reep_players.height == 2  # Coach gefiltert
    assert result.reep_teams.height == 2
    assert result.espn_teams.height == 2
    assert result.espn_games.height == 1
    assert len(result.raw_files) == 5  # 3x TM + 2x reep
    # Duplikat-Transparenz: sauberer Bestand weist 0 je Register-Tabelle aus.
    assert result.duplicates == {"player": 0, "club": 0, "game": 0}
