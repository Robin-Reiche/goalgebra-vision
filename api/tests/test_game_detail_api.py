"""Spieldetail-Endpoint (Story 2.2): I/O-Matrix gegen die Games-Fixture."""

from fastapi.testclient import TestClient

from squadvector_api.main import app
from test_games_api import VERSION, _activate, _make_games_snapshot, _write_manifest, _write_pointer

client = TestClient(app)


def _detail(game_id):
    return client.get(f"/api/games/{game_id}")


def test_known_game_returns_spielkopf(isolated_data_dir):
    _activate(isolated_data_dir)
    response = _detail(1001)
    assert response.status_code == 200
    body = response.json()
    assert body["meta"]["snapshot_id"] == VERSION
    data = body["data"]
    spiel = data["spiel"]
    assert spiel["game_id"] == 1001
    assert spiel["status"] == "beendet"
    assert (spiel["home_name"], spiel["away_name"]) == (
        "FC Bayern München",
        "Bayer 04 Leverkusen",
    )
    assert (spiel["home_goals"], spiel["away_goals"]) == (2, 1)
    assert spiel["kickoff_utc"] == "2026-05-09T13:30:00+00:00"
    assert data["wettbewerb_name"] == "Bundesliga"
    assert data["wettbewerb_country"] == "Germany"
    assert data["spieltag"] == "33. Spieltag"
    assert data["datum"] == "2026-05-09"
    assert data["stadion"] == "Allianz Arena"


def test_game_with_weather_carries_values(isolated_data_dir):
    _activate(isolated_data_dir)
    wetter = _detail(1001).json()["data"]["wetter"]
    assert wetter == {
        "temperatur_c": 14.2,
        "niederschlag_mm": 0.3,
        "wind_kmh": 11.5,
        "quelle": "open-meteo-archive",
    }


def test_missing_single_weather_value_stays_null(isolated_data_dir):
    _activate(isolated_data_dir)
    wetter = _detail(1002).json()["data"]["wetter"]
    assert wetter["temperatur_c"] is None  # NULL heisst unbekannt, nie 0
    assert wetter["niederschlag_mm"] == 0.0
    assert wetter["wind_kmh"] == 21.0


def test_game_without_weather_row_has_null_wetter(isolated_data_dir):
    _activate(isolated_data_dir)
    assert _detail(2001).json()["data"]["wetter"] is None


def test_all_null_weather_row_behaves_like_missing(isolated_data_dir):
    _activate(isolated_data_dir)
    assert _detail(4001).json()["data"]["wetter"] is None


def test_h2h_returns_latest_five_duels_newest_first(isolated_data_dir):
    _activate(isolated_data_dir)
    h2h = _detail(1001).json()["data"]["h2h"]
    assert [d["game_id"] for d in h2h] == [8106, 8105, 8104, 8103, 8102]
    juengstes = h2h[0]
    assert juengstes["datum"] == "2025-11-30"
    assert (juengstes["home_name"], juengstes["away_name"]) == (
        "FC Bayern München",
        "Bayer 04 Leverkusen",
    )
    assert (juengstes["home_goals"], juengstes["away_goals"]) == (4, 0)


def test_fewer_than_five_duels_without_padding(isolated_data_dir):
    """Vor dem Duell 8102 (2024-09-28) gibt es genau ein frueheres: 8101."""
    _activate(isolated_data_dir)
    h2h = _detail(8102).json()["data"]["h2h"]
    assert [d["game_id"] for d in h2h] == [8101]


def test_no_earlier_duels_is_empty_list(isolated_data_dir):
    _activate(isolated_data_dir)
    body = _detail(2001).json()
    assert body["data"]["h2h"] == []


def test_form_is_sun_from_team_perspective_chronological(isolated_data_dir):
    _activate(isolated_data_dir)
    data = _detail(1001).json()["data"]
    heim = data["form_heim"]
    assert heim["club_id"] == 27
    assert heim["name"] == "FC Bayern München"
    # Chronologisch (aeltestes zuerst): 8102 U, 8103 U, 8104 S, 8105 U, 8106 S.
    assert [(e["game_id"], e["ausgang"]) for e in heim["spiele"]] == [
        (8102, "U"), (8103, "U"), (8104, "S"), (8105, "U"), (8106, "S"),
    ]
    auswaerts = data["form_auswaerts"]
    assert auswaerts["club_id"] == 15
    assert [(e["game_id"], e["ausgang"]) for e in auswaerts["spiele"]] == [
        (8102, "U"), (8103, "U"), (8104, "N"), (8105, "U"), (8106, "N"),
    ]


def test_upcoming_game_has_kickoff_absences_and_h2h_incl_latest(isolated_data_dir):
    _activate(isolated_data_dir)
    data = _detail(9001).json()["data"]
    spiel = data["spiel"]
    assert spiel["status"] == "anstehend"
    assert spiel["kickoff_utc"] == "2026-05-16T13:30:00+00:00"
    assert (spiel["home_goals"], spiel["away_goals"]) == (None, None)
    # Fuer das anstehende Spiel zaehlt auch das beendete 1001 zur Historie.
    assert [d["game_id"] for d in data["h2h"]] == [1001, 8106, 8105, 8104, 8103]
    assert data["form_heim"]["spiele"][-1] == {
        "game_id": 1001,
        "datum": "2026-05-09",
        "ausgang": "S",
    }
    # Statusabhaengige Absence-Texte (anstehend), Codes bleiben stabil.
    assert data["statistiken"]["absence"]["code"] == "not_covered"
    assert "Anpfiff" in data["statistiken"]["absence"]["erklaerung"]
    assert data["aufstellungen"]["absence"]["code"] == "not_covered"
    assert data["vorhersage"]["absence"]["code"] == "no_prediction"


def test_finished_game_absence_slots_are_german_not_covered(isolated_data_dir):
    _activate(isolated_data_dir)
    data = _detail(1001).json()["data"]
    for panel in ("statistiken", "aufstellungen"):
        slot = data[panel]
        assert slot["data"] is None
        assert slot["absence"]["code"] == "not_covered"
        assert "späteren Ausbaustufe" in slot["absence"]["erklaerung"]
    assert data["vorhersage"]["absence"]["code"] == "no_prediction"
    assert "Vorhersage" in data["vorhersage"]["absence"]["erklaerung"]


def test_unknown_game_id_is_404_problem_json(isolated_data_dir):
    _activate(isolated_data_dir)
    response = _detail(999999)
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["title"] == "Nicht gefunden"
    assert body["detail"] == "Unbekanntes Spiel '999999'."
    assert body["instance"] == "/api/games/999999"


def test_non_numeric_game_id_is_422_problem_json(isolated_data_dir):
    _activate(isolated_data_dir)
    response = _detail("abc")
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["detail"] == "Die Anfrage enthält ungültige Parameter."


def test_out_of_range_game_id_is_422(isolated_data_dir):
    """IDs ausserhalb des BIGINT-/Registerbereichs sind Eingabefehler,
    kein Snapshot-Lesefehler."""
    _activate(isolated_data_dir)
    for kaputt in ("0", "-5", str(2**64)):
        response = _detail(kaputt)
        assert response.status_code == 422
        assert response.headers["content-type"].startswith(
            "application/problem+json"
        )


def test_no_active_snapshot_is_defined_state(isolated_data_dir):
    response = _detail(1001)
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None
    assert body["meta"]["data_status"] == "Kein Snapshot aktiv"


def test_old_snapshot_without_game_tables_is_refused_german(isolated_data_dir):
    snap_dir = _make_games_snapshot(isolated_data_dir, with_games=False)
    _write_manifest(snap_dir)
    _write_pointer(isolated_data_dir)
    response = _detail(1001)
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert "trägt keine Spieldaten" in body["meta"]["data_status"]
    assert "squadvector-pipeline build" in body["meta"]["data_status"]


def test_old_snapshot_without_weather_table_degrades_only_weather(isolated_data_dir):
    """Alt-Snapshot ohne stats.game_weather: Wetter fehlt, Rest der Seite
    funktioniert (Tabelle einzeln abgefangen, I/O-Matrix)."""
    _activate(isolated_data_dir, with_weather=False)
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data is not None
    assert data["wetter"] is None
    assert data["stadion"] == "Allianz Arena"
    assert len(data["h2h"]) == 5


def test_h2h_skips_finished_duel_with_null_goals(isolated_data_dir):
    """Ein beendetes Duell ohne Endstand (NULL-Tore) belegt keinen der 5
    H2H-Slots: es wird herausgefiltert (wie _team_form), nicht mitgezaehlt."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute(
            "INSERT INTO core.game VALUES "
            "(8107, 'L1', 2025, '20. Spieltag', '2026-01-15', 15, 27, "
            "'Bayer 04 Leverkusen', 'FC Bayern München', 'domestic_league', "
            "NULL, NULL, '2026-01-15 19:30:00', 'beendet', NULL, NULL, NULL)"
        )
    finally:
        con.close()
    h2h = _detail(1001).json()["data"]["h2h"]
    # 8107 fehlt, und es verdraengt auch nicht das fuenfte Duell (8102).
    assert [d["game_id"] for d in h2h] == [8106, 8105, 8104, 8103, 8102]


def test_garbage_weather_cell_degrades_only_weather(isolated_data_dir):
    """Eine kaputte Wetterzelle degradiert nur die Wetterzeile: die Seite
    antwortet 200 mit wetter null, Spielkopf und H2H bleiben intakt."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute("DROP TABLE stats.game_weather")
        con.execute(
            "CREATE TABLE stats.game_weather (game_id BIGINT, "
            "temperatur_c VARCHAR, niederschlag_mm DOUBLE, "
            "wind_kmh DOUBLE, quelle VARCHAR)"
        )
        con.execute(
            "INSERT INTO stats.game_weather VALUES "
            "(1001, 'kaputt', 0.3, 11.5, 'open-meteo-archive')"
        )
    finally:
        con.close()
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data is not None
    assert data["wetter"] is None
    assert data["stadion"] == "Allianz Arena"
    assert len(data["h2h"]) == 5


def test_garbage_status_is_defined_state_not_500(isolated_data_dir):
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute("UPDATE core.game SET status = 'unfug' WHERE game_id = 1001")
    finally:
        con.close()
    response = _detail(1001)
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None
