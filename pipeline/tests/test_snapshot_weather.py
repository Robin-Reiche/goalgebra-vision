"""Wetter-Build-Schritt (Story 2.2): Parsing, Join, Cache, Degradation.

Netzfrei: alle Open-Meteo-Antworten kommen als JSON-Fixtures ueber den
injizierbaren ``fetch_json``-Parameter, der no_network-Guard sichert das ab.
"""

import json
from datetime import datetime, timezone

import duckdb
import pytest

from squadvector_pipeline.inventory.throttle import Throttle
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.weather import (
    QUELLE_ARCHIVE,
    QUELLE_FORECAST,
    StadiumGeocode,
    load_stadion_geocodes,
    run_weather_step,
)

pytestmark = pytest.mark.usefixtures("no_network")

CUTOFF = datetime(2026, 7, 12, 9, 0, 0, tzinfo=timezone.utc)

GEOCODES = {
    27: StadiumGeocode(club_id=27, stadion="Allianz Arena", lat=48.2188, lon=11.6247),
    16: StadiumGeocode(club_id=16, stadion="SIGNAL IDUNA PARK", lat=51.4926, lon=7.4517),
}


def _staging_db(tmp_path, games):
    """Minimale Staging-DB: core.game mit den vom Schritt gelesenen Spalten."""
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("core", "stats"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, home_club_id BIGINT, "
            "home_club_name VARCHAR, kickoff_utc TIMESTAMP)"
        )
        # Fixtures bleiben 3-Tupel (game_id, home_club_id, kickoff_utc);
        # der Vereinsname ist nur fuer die Geocode-Luecken-Warnung relevant.
        con.executemany(
            "INSERT INTO core.game VALUES (?, ?, NULL, ?)", games
        )
    finally:
        con.close()
    return db_path


def _weather_rows(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "SELECT game_id, temperatur_c, niederschlag_mm, wind_kmh, quelle "
            "FROM stats.game_weather ORDER BY game_id"
        ).fetchall()
    finally:
        con.close()


def _hourly_response(times, temps, precs, winds):
    """Antwort-Struktur laut Datenkatalog (hourly.time plus Variablen-Listen)."""
    return {
        "latitude": 48.2,
        "longitude": 11.6,
        "hourly": {
            "time": times,
            "temperature_2m": temps,
            "precipitation": precs,
            "wind_speed_10m": winds,
        },
    }


def test_load_geocodes_missing_file_returns_none(tmp_path):
    assert load_stadion_geocodes(tmp_path / "stadion_geocodes.yaml") is None


def test_load_geocodes_parses_valid_file(tmp_path):
    path = tmp_path / "stadion_geocodes.yaml"
    path.write_text(
        "stadien:\n  27:\n    stadion: Allianz Arena\n    lat: 48.2188\n    lon: 11.6247\n",
        encoding="utf-8",
    )
    geocodes = load_stadion_geocodes(path)
    assert geocodes == {
        27: StadiumGeocode(club_id=27, stadion="Allianz Arena", lat=48.2188, lon=11.6247)
    }


@pytest.mark.parametrize(
    "inhalt, fehler",
    [
        ("stadien: []\n", "Abschnitt 'stadien'"),
        (
            "stadien:\n  bayern:\n    stadion: X\n    lat: 1\n    lon: 1\n",
            "keine ganzzahlige club_id",
        ),
        (
            "stadien:\n  27:\n    stadion: X\n    lat: 91\n    lon: 1\n",
            "ungueltiges Feld 'lat'",
        ),
        (
            "stadien:\n  27:\n    stadion: X\n    lat: 1\n    lon: -181\n",
            "ungueltiges Feld 'lon'",
        ),
        ("stadien:\n  27:\n    stadion: ''\n    lat: 1\n    lon: 1\n", "'stadion'"),
        (
            "stadien:\n  27:\n    stadion: X\n    lat: 1\n    lon: 1\n    tippfehler: 1\n",
            "unbekannte",
        ),
    ],
)
def test_load_geocodes_rejects_broken_file_with_german_message(tmp_path, inhalt, fehler):
    path = tmp_path / "stadion_geocodes.yaml"
    path.write_text(inhalt, encoding="utf-8")
    with pytest.raises(SnapshotError, match=fehler):
        load_stadion_geocodes(path)


def test_archive_join_writes_values_at_kickoff_hour(tmp_path):
    """Join Kickoff-Stunde -> Stundenwerte; NULL-Einzelwerte bleiben NULL."""
    db_path = _staging_db(
        tmp_path,
        [
            [1001, 27, "2026-05-09 13:30:00"],  # 13:00-UTC-Stunde
            [1002, 27, "2026-05-09 18:30:00"],  # Stunde mit NULL-Temperatur
            [1003, 99, "2026-05-09 13:30:00"],  # kein Geocode: keine Zeile
            [1004, None, "2026-05-09 13:30:00"],  # ohne Heimverein: keine Zeile
        ],
    )
    response = _hourly_response(
        ["2026-05-09T13:00", "2026-05-09T18:00"],
        [14.2, None],
        [0.0, 1.3],
        [11.5, 20.0],
    )
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return response

    summary = run_weather_step(
        db_path,
        tmp_path / "data",
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    rows = _weather_rows(db_path)
    assert rows == [
        (1001, 14.2, 0.0, 11.5, QUELLE_ARCHIVE),
        (1002, None, 1.3, 20.0, QUELLE_ARCHIVE),
    ]
    assert summary["spiele_mit_wetter"] == 2
    assert summary["spiele_mit_kickoff"] == 4
    assert len(calls) == 1
    assert calls[0].startswith("https://archive-api.open-meteo.com/v1/archive?")
    assert "start_date=2026-05-09" in calls[0]
    assert "timezone=UTC" in calls[0]


def test_recent_game_uses_forecast_api(tmp_path):
    """Spiele juenger als die ERA5-Verzoegerung laufen ueber die Forecast-API."""
    db_path = _staging_db(tmp_path, [[2001, 27, "2026-07-10 18:30:00"]])
    response = _hourly_response(["2026-07-10T18:00"], [21.0], [0.0], [8.0])
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return response

    run_weather_step(
        db_path,
        tmp_path / "data",
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    assert _weather_rows(db_path) == [(2001, 21.0, 0.0, 8.0, QUELLE_FORECAST)]
    assert len(calls) == 1
    assert calls[0].startswith("https://api.open-meteo.com/v1/forecast?")
    assert "past_days=2" in calls[0]


def test_batch_request_covers_multiple_stadiums(tmp_path):
    """Mehrere Stadien je Request (Komma-Listen laut Katalog), Antwort-Array
    wird in Request-Reihenfolge aufgeteilt und je Verein gecacht."""
    db_path = _staging_db(
        tmp_path,
        [[1001, 27, "2026-05-09 13:30:00"], [1002, 16, "2026-05-08 18:30:00"]],
    )
    responses = [
        _hourly_response(["2026-05-08T18:00", "2026-05-09T13:00"], [10.0, 12.0], [0.0, 0.0], [5.0, 6.0]),
        _hourly_response(["2026-05-08T18:00", "2026-05-09T13:00"], [9.0, 11.0], [2.0, 0.0], [15.0, 7.0]),
    ]
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return responses

    data_dir = tmp_path / "data"
    run_weather_step(
        db_path,
        data_dir,
        GEOCODES,
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    assert len(calls) == 1
    # Reihenfolge im Batch: club_id-sortiert (16 vor 27).
    assert "latitude=51.4926%2C48.2188" in calls[0]
    # Club 16 ist Erster im Batch (club_id-sortiert) und bekommt die erste
    # Antwort; Spiel 1001 (Club 27) joint die 13:00-Stunde der zweiten.
    assert _weather_rows(db_path) == [
        (1001, 11.0, 0.0, 7.0, QUELLE_ARCHIVE),
        (1002, 10.0, 0.0, 5.0, QUELLE_ARCHIVE),
    ]
    for club_id in (16, 27):
        cache = json.loads(
            (data_dir / "raw" / "wetter" / f"archive_{club_id}.json").read_text(
                encoding="utf-8"
            )
        )
        assert cache["start_date"] == "2026-05-08"
        assert cache["end_date"] == "2026-05-09"


def test_archive_cache_hit_avoids_refetch(tmp_path):
    """Archive nie neu abrufen: deckt der Cache den Bereich ab, 0 Requests."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-05-09 13:30:00"]])
    data_dir = tmp_path / "data"
    cache_dir = data_dir / "raw" / "wetter"
    cache_dir.mkdir(parents=True)
    (cache_dir / "archive_27.json").write_text(
        json.dumps(
            {
                "club_id": 27,
                "lat": 48.2188,
                "lon": 11.6247,
                "start_date": "2026-05-01",
                "end_date": "2026-05-31",
                "response": _hourly_response(["2026-05-09T13:00"], [14.0], [0.5], [9.0]),
            }
        ),
        encoding="utf-8",
    )

    def fake_fetch(url):
        raise AssertionError("Cache-Treffer darf nicht ins Netz")

    summary = run_weather_step(
        db_path,
        data_dir,
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    assert _weather_rows(db_path) == [(1001, 14.0, 0.5, 9.0, QUELLE_ARCHIVE)]
    assert summary == {
        "spiele_mit_kickoff": 1,
        "spiele_mit_wetter": 1,
        "requests": 0,
        "cache_treffer": 1,
    }


def test_stale_forecast_cache_from_previous_day_is_refetched(tmp_path):
    """Forecast-Cache traegt ein Tages-TTL: ein Eintrag von einem frueheren
    Berlin-Tag zaehlt als Miss und wird neu geholt (Prognosen aendern sich)."""
    db_path = _staging_db(tmp_path, [[2001, 27, "2026-07-13 18:30:00"]])
    data_dir = tmp_path / "data"
    cache_dir = data_dir / "raw" / "wetter"
    cache_dir.mkdir(parents=True)
    (cache_dir / "forecast_27.json").write_text(
        json.dumps(
            {
                "club_id": 27,
                "lat": 48.2188,
                "lon": 11.6247,
                "start_date": "2026-07-13",
                "end_date": "2026-07-13",
                "geladen": "2026-07-11T09:00:00+00:00",  # Vortag
                "response": _hourly_response(["2026-07-13T18:00"], [99.0], [9.0], [99.0]),
            }
        ),
        encoding="utf-8",
    )
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return _hourly_response(["2026-07-13T18:00"], [22.0], [0.0], [6.0])

    summary = run_weather_step(
        db_path,
        data_dir,
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    assert len(calls) == 1
    assert summary["cache_treffer"] == 0
    # Die frische Antwort gewinnt und wird mit neuem geladen-Stempel gecacht.
    assert _weather_rows(db_path) == [(2001, 22.0, 0.0, 6.0, QUELLE_FORECAST)]
    cache = json.loads((cache_dir / "forecast_27.json").read_text(encoding="utf-8"))
    assert cache["geladen"] == CUTOFF.isoformat()


def test_same_day_forecast_cache_is_hit(tmp_path):
    """Innerhalb des Berlin-Tags des Stichtags bleibt der Forecast-Cache
    ein Treffer (kein Neuabruf im selben Build-Tag)."""
    db_path = _staging_db(tmp_path, [[2001, 27, "2026-07-13 18:30:00"]])
    data_dir = tmp_path / "data"
    cache_dir = data_dir / "raw" / "wetter"
    cache_dir.mkdir(parents=True)
    (cache_dir / "forecast_27.json").write_text(
        json.dumps(
            {
                "club_id": 27,
                "geladen": "2026-07-12T03:00:00+00:00",  # selber Berlin-Tag
                "response": _hourly_response(["2026-07-13T18:00"], [20.0], [0.0], [5.0]),
            }
        ),
        encoding="utf-8",
    )

    def fake_fetch(url):
        raise AssertionError("Cache-Treffer darf nicht ins Netz")

    summary = run_weather_step(
        db_path,
        data_dir,
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    assert summary["cache_treffer"] == 1
    assert _weather_rows(db_path) == [(2001, 20.0, 0.0, 5.0, QUELLE_FORECAST)]


def test_cache_without_response_key_is_miss(tmp_path):
    """Ein Cache-Eintrag ohne response-Feld zaehlt als Miss (Neuabruf),
    auch wenn Standort und Datumsbereich passen."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-05-09 13:30:00"]])
    data_dir = tmp_path / "data"
    cache_dir = data_dir / "raw" / "wetter"
    cache_dir.mkdir(parents=True)
    (cache_dir / "archive_27.json").write_text(
        json.dumps(
            {
                "club_id": 27,
                "lat": 48.2188,
                "lon": 11.6247,
                "start_date": "2026-05-01",
                "end_date": "2026-05-31",
                # kein "response"-Feld
            }
        ),
        encoding="utf-8",
    )
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return _hourly_response(["2026-05-09T13:00"], [14.0], [0.0], [9.0])

    summary = run_weather_step(
        db_path,
        data_dir,
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    assert len(calls) == 1
    assert summary["cache_treffer"] == 0
    assert _weather_rows(db_path) == [(1001, 14.0, 0.0, 9.0, QUELLE_ARCHIVE)]


def test_all_null_archive_response_is_not_cached(tmp_path):
    """Eine Archive-Antwort ohne einen einzigen Wert fuer die angefragten
    Kickoff-Stunden (ERA5-Nachlaufgrenze) wird nicht gecacht: ein spaeterer
    Build ruft neu ab statt die Luecke fuer immer festzuschreiben."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-05-09 13:30:00"]])
    data_dir = tmp_path / "data"
    response = _hourly_response(["2026-05-09T13:00"], [None], [None], [None])
    run_weather_step(
        db_path,
        data_dir,
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=lambda url: response,
        throttle=Throttle(0.0),
    )
    assert _weather_rows(db_path) == []
    assert not (data_dir / "raw" / "wetter" / "archive_27.json").exists()


def test_game_beyond_forecast_window_is_skipped_without_cache(tmp_path, caplog):
    """Spiele ausserhalb des 16-Tage-Forecast-Fensters werden bei der
    Planung uebersprungen (Logzeile): kein Request, kein Cache-Eintrag,
    der den Abruf in spaeteren Builds maskieren wuerde."""
    db_path = _staging_db(tmp_path, [[7001, 27, "2026-08-15 13:30:00"]])
    data_dir = tmp_path / "data"

    def fake_fetch(url):
        raise AssertionError("ausserhalb des Fensters darf nichts geholt werden")

    with caplog.at_level("INFO", logger="squadvector.snapshot"):
        summary = run_weather_step(
            db_path,
            data_dir,
            {27: GEOCODES[27]},
            cutoff=CUTOFF,
            fetch_json=fake_fetch,
            throttle=Throttle(0.0),
        )
    assert summary["requests"] == 0
    assert _weather_rows(db_path) == []
    assert not (data_dir / "raw" / "wetter" / "forecast_27.json").exists()
    assert any("Forecast-Fensters" in r.getMessage() for r in caplog.records)


def test_archive_cache_outside_range_is_refetched(tmp_path):
    """Neue Spiele ausserhalb des gecachten Bereichs holen frisch nach."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-06-15 13:30:00"]])
    data_dir = tmp_path / "data"
    cache_dir = data_dir / "raw" / "wetter"
    cache_dir.mkdir(parents=True)
    (cache_dir / "archive_27.json").write_text(
        json.dumps(
            {
                "club_id": 27,
                "lat": 48.2188,
                "lon": 11.6247,
                "start_date": "2026-05-01",
                "end_date": "2026-05-31",
                "response": _hourly_response([], [], [], []),
            }
        ),
        encoding="utf-8",
    )
    calls = []

    def fake_fetch(url):
        calls.append(url)
        return _hourly_response(["2026-06-15T13:00"], [25.0], [0.0], [4.0])

    run_weather_step(
        db_path,
        data_dir,
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=fake_fetch,
        throttle=Throttle(0.0),
    )
    assert len(calls) == 1
    assert _weather_rows(db_path) == [(1001, 25.0, 0.0, 4.0, QUELLE_ARCHIVE)]


def test_network_failure_degrades_without_abort(tmp_path, caplog):
    """Open-Meteo nicht erreichbar: Build-Schritt laeuft durch, Tabelle
    existiert leer, Logzeile — nie ein Abbruch (I/O-Matrix)."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-05-09 13:30:00"]])

    def fake_fetch(url):
        raise OSError("Netz weg")

    with caplog.at_level("WARNING", logger="squadvector.snapshot"):
        summary = run_weather_step(
            db_path,
            tmp_path / "data",
            {27: GEOCODES[27]},
            cutoff=CUTOFF,
            fetch_json=fake_fetch,
            throttle=Throttle(0.0),
        )
    assert _weather_rows(db_path) == []
    assert summary["spiele_mit_wetter"] == 0
    assert any("Abruf fehlgeschlagen" in r.getMessage() for r in caplog.records)


def test_structurally_unexpected_response_degrades(tmp_path, caplog):
    """Antwort ohne dokumentierte hourly-Struktur: Warnung, keine Zeilen."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-05-09 13:30:00"]])

    def fake_fetch(url):
        return {"unerwartet": True}

    with caplog.at_level("WARNING", logger="squadvector.snapshot"):
        run_weather_step(
            db_path,
            tmp_path / "data",
            {27: GEOCODES[27]},
            cutoff=CUTOFF,
            fetch_json=fake_fetch,
            throttle=Throttle(0.0),
        )
    assert _weather_rows(db_path) == []
    assert any("hourly-Struktur" in r.getMessage() for r in caplog.records)


def test_all_null_hour_writes_no_row(tmp_path):
    """Eine Stunde ganz ohne Werte erzeugt keine Zeile (NULL heisst
    unbekannt, eine leere Zeile waere ein Pseudo-Treffer)."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-05-09 13:30:00"]])
    response = _hourly_response(["2026-05-09T13:00"], [None], [None], [None])
    run_weather_step(
        db_path,
        tmp_path / "data",
        {27: GEOCODES[27]},
        cutoff=CUTOFF,
        fetch_json=lambda url: response,
        throttle=Throttle(0.0),
    )
    assert _weather_rows(db_path) == []


def test_without_geocodes_skips_with_log(tmp_path, caplog):
    """Ohne Geocode-Datei laeuft die Phase leer durch (Degradation)."""
    db_path = _staging_db(tmp_path, [[1001, 27, "2026-05-09 13:30:00"]])

    def fake_fetch(url):
        raise AssertionError("ohne Geocodes darf nichts geholt werden")

    with caplog.at_level("WARNING", logger="squadvector.snapshot"):
        summary = run_weather_step(
            db_path,
            tmp_path / "data",
            None,
            cutoff=CUTOFF,
            fetch_json=fake_fetch,
            throttle=Throttle(0.0),
        )
    assert summary["requests"] == 0
    assert _weather_rows(db_path) == []
    assert any("uebersprungen" in r.getMessage() for r in caplog.records)
