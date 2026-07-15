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
    # Statusabhaengige Absence-Texte (anstehend), Codes bleiben stabil;
    # Aufstellungen sind seit Story 2.5 fuer anstehende Spiele die
    # no_prediction-Absence (Prognose folgt Epic 7).
    assert data["statistiken"]["absence"]["code"] == "not_covered"
    assert "Anpfiff" in data["statistiken"]["absence"]["erklaerung"]
    assert data["aufstellungen"]["absence"]["code"] == "no_prediction"
    assert data["vorhersage"]["absence"]["code"] == "no_prediction"


def test_finished_game_absence_slots_are_german_not_covered(isolated_data_dir):
    """Vorhersage bleibt Absence; ein beendetes Spiel ohne Lineup-Zeilen
    (8106) traegt die Aufstellungen-Absence not_covered — die Statistiken
    und Aufstellungen von 1001 tragen seit 2.3/2.5 der data-Zweig."""
    _activate(isolated_data_dir)
    data = _detail(8106).json()["data"]
    slot = data["aufstellungen"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "not_covered"
    assert "Aufstellungen" in slot["absence"]["erklaerung"]
    assert data["vorhersage"]["absence"]["code"] == "no_prediction"
    assert "Vorhersage" in data["vorhersage"]["absence"]["erklaerung"]


def test_statistiken_data_traegt_alle_perioden_mit_quelle(isolated_data_dir):
    """Spiel mit Perioden-Stats: data mit gesamt/1hz/2hz, Kategorien als
    heim/auswaerts-Paare, xG mit eigener Quellspalte (AR-15)."""
    _activate(isolated_data_dir)
    slot = _detail(1001).json()["data"]["statistiken"]
    assert slot["absence"] is None
    perioden = slot["data"]["perioden"]
    assert [p["periode"] for p in perioden] == ["gesamt", "1hz", "2hz"]
    gesamt = {k["kategorie"]: k for k in perioden[0]["kategorien"]}
    assert list(gesamt) == [
        "ballbesitz_pct", "schuesse", "schuesse_aufs_tor", "ecken", "fouls", "xg",
    ]
    assert gesamt["ballbesitz_pct"]["label"] == "Ballbesitz"
    assert (gesamt["ballbesitz_pct"]["heim"], gesamt["ballbesitz_pct"]["auswaerts"]) == (55.0, 45.0)
    assert gesamt["schuesse"]["quelle"] == "sofascore"
    assert (gesamt["xg"]["heim"], gesamt["xg"]["auswaerts"]) == (0.98, 1.37)
    assert gesamt["xg"]["quelle"] == "sofascore"


def test_statistiken_nur_gesamt_ohne_tote_optionen(isolated_data_dir):
    """Nur Gesamtwerte: genau eine Periode in der Response; Ecken (beidseitig
    NULL) fehlen komplett, einseitige Werte bleiben einseitig (nie 0)."""
    _activate(isolated_data_dir)
    perioden = _detail(4001).json()["data"]["statistiken"]["data"]["perioden"]
    assert [p["periode"] for p in perioden] == ["gesamt"]
    kategorien = {k["kategorie"]: k for k in perioden[0]["kategorien"]}
    assert "ecken" not in kategorien
    assert "xg" not in kategorien
    assert kategorien["schuesse_aufs_tor"]["heim"] is None
    assert kategorien["schuesse_aufs_tor"]["auswaerts"] == 1.0


def test_spiel_ohne_stats_hat_absence_mit_verfuegbar_zeile(isolated_data_dir):
    """Beendetes Spiel ohne match_stats-Zeilen: Absence not_covered mit
    Erklaerung und der Zeile 'Verfügbar: …' (UX-DR3)."""
    _activate(isolated_data_dir)
    slot = _detail(8106).json()["data"]["statistiken"]
    assert slot["data"] is None
    absence = slot["absence"]
    assert absence["code"] == "not_covered"
    assert "Match-Statistiken" in absence["erklaerung"]
    # Abgedeckt sind L1 (1001, Saison 2025) und ES1/'LaLiga' (4001).
    assert absence["verfuegbar"] == "Verfügbar: Bundesliga 2025/26, LaLiga 2025/26"


def test_alt_snapshot_ohne_match_stats_tabelle_degradiert_nur_slot(isolated_data_dir):
    """Alt-Snapshot ohne stats.match_stats: Absence statt Fehler, der Rest
    der Seite bleibt intakt (kein 500)."""
    _activate(isolated_data_dir, with_match_stats=False)
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["statistiken"]["data"] is None
    assert data["statistiken"]["absence"]["code"] == "not_covered"
    assert data["statistiken"]["absence"]["verfuegbar"] is None
    assert data["stadion"] == "Allianz Arena"
    assert len(data["h2h"]) == 5


def test_kaputte_stats_zeile_degradiert_nur_den_slot(isolated_data_dir):
    """Unfug-Zelltyp in stats.match_stats: nur der Statistiken-Slot wird
    zur Absence (source_failed, ehrlicher Text statt "noch keine"),
    Spielkopf und H2H antworten weiter mit 200."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute("DROP TABLE stats.match_stats")
        con.execute(
            "CREATE TABLE stats.match_stats (game_id BIGINT, periode VARCHAR, "
            "ballbesitz_pct_heim VARCHAR, ballbesitz_pct_auswaerts DOUBLE, "
            "schuesse_heim BIGINT, schuesse_auswaerts BIGINT, "
            "schuesse_aufs_tor_heim BIGINT, schuesse_aufs_tor_auswaerts BIGINT, "
            "ecken_heim BIGINT, ecken_auswaerts BIGINT, "
            "fouls_heim BIGINT, fouls_auswaerts BIGINT, "
            "xg_heim DOUBLE, xg_auswaerts DOUBLE, "
            "xg_quelle VARCHAR, quelle VARCHAR)"
        )
        con.execute(
            "INSERT INTO stats.match_stats VALUES "
            "(1001, 'gesamt', 'kaputt', 45, 14, 17, 5, 6, 5, 6, 11, 10, "
            "0.98, 1.37, 'sofascore', 'sofascore')"
        )
    finally:
        con.close()
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data is not None
    assert data["statistiken"]["data"] is None
    absence = data["statistiken"]["absence"]
    assert absence["code"] == "source_failed"
    assert "nicht lesen" in absence["erklaerung"]
    assert "squadvector-pipeline build" in absence["erklaerung"]
    assert data["stadion"] == "Allianz Arena"
    assert len(data["h2h"]) == 5


def test_statistiken_slot_schema_erzwingt_genau_eines():
    """Absence-Vertrag im Schema (AD-7): weder beides noch keines von
    data/absence ist konstruierbar."""
    import pytest
    from pydantic import ValidationError

    from squadvector_api.main import Absence, StatistikenData, StatistikenSlot

    with pytest.raises(ValidationError):
        StatistikenSlot()
    with pytest.raises(ValidationError):
        StatistikenSlot(
            data=StatistikenData(perioden=[]),
            absence=Absence(code="not_covered", erklaerung="x"),
        )


def test_anstehendes_spiel_absence_ohne_verfuegbar_zeile(isolated_data_dir):
    """Anstehende Spiele: der Text "entstehen erst nach Anpfiff" steht fuer
    sich, die Zeile 'Verfügbar: …' bleibt beendet/live vorbehalten."""
    _activate(isolated_data_dir)
    absence = _detail(9001).json()["data"]["statistiken"]["absence"]
    assert absence["code"] == "not_covered"
    assert "Anpfiff" in absence["erklaerung"]
    assert absence["verfuegbar"] is None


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
            "NULL, NULL, '2026-01-15 19:30:00', 'beendet', NULL, NULL, NULL, "
            "NULL, NULL)"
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


# --- Event-Timeline und Momentum (Story 2.4) --------------------------------


def test_timeline_sofascore_traegt_tupel_kartenfarbe_und_referenzen(isolated_data_dir):
    """Spiel mit Sofascore-Events: Minutenreihenfolge, echtes Tupel (45+2),
    Kartenfarbe, Spieler-Referenzen mit Namen aus dem core.player-Join."""
    _activate(isolated_data_dir)
    slot = _detail(1001).json()["data"]["timeline"]
    assert slot["absence"] is None
    events = slot["data"]["events"]
    assert [e["event_id"] for e in events] == [
        "1001_000", "1001_001", "1001_002", "1001_003",
    ]
    tor = events[0]
    assert (tor["typ"], tor["periode"], tor["minute"], tor["minute_added"]) == (
        "tor", 1, 45, 2,
    )
    assert tor["heim"] is True
    assert tor["quelle"] == "sofascore"
    assert tor["tor_art"] == "regular"
    # Das zweite Tor (1001_003) ist ein Elfmeter.
    assert events[3]["tor_art"] == "elfmeter"
    assert tor["spieler"] == {"player_id": 501, "name": "Harry Kane"}
    assert tor["assist"] == {"player_id": 503, "name": "Jamal Musiala"}
    karte = events[1]
    assert (karte["karten_typ"], karte["heim"]) == ("gelb", False)
    assert karte["spieler"]["name"] == "Granit Xhaka"
    wechsel = events[2]
    assert wechsel["spieler"]["name"] == "Jamal Musiala"
    assert wechsel["spieler_ein"] == {"player_id": 504, "name": "Thomas Müller"}


def test_timeline_referenz_ohne_registernamen_bleibt_ohne_name(isolated_data_dir):
    """Event-Spieler mit Minimal-Nachtrag (name NULL): Referenz mit
    player_id, aber ohne Namen — das UI rendert gewollt einen Link mit
    Fallback-Text "Spieler {id}" auf die Platzhalterseite (AR-5 verbietet
    falsche Zuordnung, nicht den Link auf die kanonische ID)."""
    _activate(isolated_data_dir)
    events = _detail(1001).json()["data"]["timeline"]["data"]["events"]
    nachtrag_tor = events[3]
    assert nachtrag_tor["spieler"] == {"player_id": 502, "name": None}


def test_timeline_tm_events_haben_flache_minuten_ohne_zusatz(isolated_data_dir):
    """TM-Quelle: Periode abgeleitet, Zusatzminute NULL (nie geraten)."""
    _activate(isolated_data_dir)
    events = _detail(4001).json()["data"]["timeline"]["data"]["events"]
    assert [(e["minute"], e["minute_added"], e["quelle"]) for e in events] == [
        (23, None, "transfermarkt"),
        (90, None, "transfermarkt"),
    ]
    # Das Tor (4001_000) ist ein Eigentor (Story 10.3): zaehlt fuers Heim,
    # der Schuetze bleibt in ``spieler``.
    assert events[0]["tor_art"] == "eigentor"
    # Vorlage 799 ohne core.player-Zeile (LEFT-JOIN-Miss): Referenz mit
    # kanonischer ID, Name bleibt null.
    assert events[0]["assist"] == {"player_id": 799, "name": None}
    # Karte ohne Spieler-Zeile: Referenz bleibt null, kein geratener Spieler.
    assert events[1]["spieler"] is None


def test_beendetes_spiel_ohne_events_hat_timeline_absence(isolated_data_dir):
    _activate(isolated_data_dir)
    slot = _detail(8105).json()["data"]["timeline"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "not_covered"
    assert "Spielereignisse" in slot["absence"]["erklaerung"]


def test_live_spiel_timeline_absence_mit_live_text(isolated_data_dir):
    """Live-Spiel ohne Event-Zeilen: not_covered mit dem Live-Text
    (das Spiel laeuft noch), nicht dem Backfill-Text."""
    from squadvector_api.main import TIMELINE_NOT_COVERED_TEXT_LIVE

    _activate(isolated_data_dir)
    slot = _detail(2001).json()["data"]["timeline"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "not_covered"
    assert slot["absence"]["erklaerung"] == TIMELINE_NOT_COVERED_TEXT_LIVE


def test_anstehendes_spiel_timeline_absence_mit_anstehend_text(isolated_data_dir):
    """Die API liefert die typisierte Absence auch fuer anstehende Spiele
    (das Web blendet die Sektion statusgerecht aus, UX-DR9)."""
    _activate(isolated_data_dir)
    data = _detail(9001).json()["data"]
    assert data["timeline"]["absence"]["code"] == "not_covered"
    assert "Anpfiff" in data["timeline"]["absence"]["erklaerung"]
    assert data["momentum"] is None


def test_momentum_reihe_mit_tor_markern_und_datenbasis(isolated_data_dir):
    _activate(isolated_data_dir)
    momentum = _detail(1001).json()["data"]["momentum"]
    # Story 10.3: Datenbasis (schussbasierter Fallback) plus Herkunft.
    assert momentum["datenbasis"] == "schuss_xg"
    assert momentum["quelle"] == "sofascore"
    assert momentum["punkte"][0] == {"minute": 1.0, "wert": 0.0}
    assert momentum["punkte"][-1] == {"minute": 90.0, "wert": -20.0}
    # Tor-Marker: flache Minute inkl. Zusatz (45+2 -> 47), Name aus dem Join,
    # tor_art unterscheidet regular/elfmeter.
    assert momentum["tore"] == [
        {"minute": 47.0, "heim": True, "spieler_name": "Harry Kane", "tor_art": "regular"},
        {"minute": 88.0, "heim": False, "spieler_name": None, "tor_art": "elfmeter"},
    ]
    # Karten-Marker (erstmals im Graphen): die gelbe Karte in Minute 57.
    assert momentum["karten"] == [
        {"minute": 57.0, "heim": False, "karten_typ": "gelb",
         "spieler_name": "Granit Xhaka"},
    ]
    # Plausibilitaet: jeder Marker liegt im Zeitbereich der Reihe.
    minuten = [p["minute"] for p in momentum["punkte"]]
    for marker in momentum["tore"] + momentum["karten"]:
        assert min(minuten) <= marker["minute"] <= max(minuten)


def test_momentum_nur_quell_reihe_ohne_events(isolated_data_dir):
    """Spiel ohne Event-Zeilen, aber mit graph-Reihe: Datenbasis
    sofascore_graph, Marker leer (keine Events als Basis), Timeline Absence."""
    _activate(isolated_data_dir)
    data = _detail(8106).json()["data"]
    momentum = data["momentum"]
    assert momentum["datenbasis"] == "sofascore_graph"
    assert momentum["quelle"] == "sofascore"
    assert momentum["tore"] == []
    assert momentum["karten"] == []
    assert [p["minute"] for p in momentum["punkte"]] == [1.0, 90.5]
    assert data["timeline"]["absence"]["code"] == "not_covered"


def test_alt_snapshot_ohne_tor_art_rendert_regular(isolated_data_dir):
    """Alt-Snapshot (Schema 2): game_event ohne tor_art-Spalte und
    game_momentum ohne datenbasis — die Timeline rendert Tore als regular,
    die Momentum-Sektion ordnet sofascore der Datenbasis sofascore_graph zu,
    kein 500 (AR-11)."""
    _activate(isolated_data_dir, legacy_events=True, legacy_momentum=True)
    data = _detail(1001).json()["data"]
    events = data["timeline"]["data"]["events"]
    assert [e["tor_art"] for e in events if e["typ"] == "tor"] == ["regular", "regular"]
    momentum = data["momentum"]
    # Alt-quelle "eigene-berechnung" bleibt als Datenbasis erhalten, die
    # Herkunft (quelle) traegt die TATSAECHLICHE alte quelle, nie hart
    # "sofascore" (M2): eine eigene-berechnung-Reihe darf nicht ueber ihre
    # Herkunft luegen.
    assert momentum["datenbasis"] == "eigene-berechnung"
    assert momentum["quelle"] == "eigene-berechnung"


def test_momentum_quell_reihe_traegt_tor_marker_geklemmt(isolated_data_dir):
    """Quell-Reihe (sofascore) MIT Events: die Tor-Marker kommen auf der
    flachen Minute (Periode 1 bei 45 gedeckelt plus Zusatz) und werden in
    die Minuten-Domain der Reihe geklemmt — die Dezimal-Achse der Quelle
    macht das zur bewussten Naeherung, nie zur Unterdrueckung."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        # 1001 bekommt eine Quell-Reihe, deren Domain (1..46.5) das
        # 45+2-Tor (flach 47) und das 88er-Tor abschneidet: beide Marker
        # muessen auf die Domain-Grenze 46.5 geklemmt werden.
        con.execute("DELETE FROM stats.game_momentum WHERE game_id = 1001")
        con.execute(
            "INSERT INTO stats.game_momentum VALUES "
            "(1001, 1, 5, 'sofascore_graph', 'sofascore'), "
            "(1001, 45.5, 20, 'sofascore_graph', 'sofascore'), "
            "(1001, 46.5, -10, 'sofascore_graph', 'sofascore')"
        )
    finally:
        con.close()
    momentum = _detail(1001).json()["data"]["momentum"]
    assert momentum["datenbasis"] == "sofascore_graph"
    assert momentum["tore"] == [
        {"minute": 46.5, "heim": True, "spieler_name": "Harry Kane", "tor_art": "regular"},
        {"minute": 46.5, "heim": False, "spieler_name": None, "tor_art": "elfmeter"},
    ]
    # Plausibilitaet: jeder Marker liegt in der Minuten-Domain der Reihe.
    minuten = [p["minute"] for p in momentum["punkte"]]
    for tor in momentum["tore"]:
        assert min(minuten) <= tor["minute"] <= max(minuten)


def test_spiel_ohne_momentum_basis_ist_null(isolated_data_dir):
    """Keine Momentum-Zeilen: momentum null (Sektion ausblenden, FR-8),
    nie eine Absence."""
    _activate(isolated_data_dir)
    data = _detail(8105).json()["data"]
    assert data["momentum"] is None


def test_alt_snapshot_ohne_event_tabellen_degradiert_je_tabelle(isolated_data_dir):
    """Alt-Snapshot ohne stats.game_event und stats.game_momentum:
    Timeline-Absence, momentum null, Seite intakt (kein 500)."""
    _activate(isolated_data_dir, with_events=False, with_momentum=False)
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["timeline"]["data"] is None
    assert data["timeline"]["absence"]["code"] == "not_covered"
    assert data["momentum"] is None
    assert data["stadion"] == "Allianz Arena"
    assert len(data["h2h"]) == 5


def test_kaputte_event_zeile_degradiert_nur_den_timeline_slot(isolated_data_dir):
    """Unfug-Typ in stats.game_event: Timeline wird source_failed, Momentum
    verliert nur die Marker-Basis, die Seite antwortet 200."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute(
            "UPDATE stats.game_event SET typ = 'unfug' WHERE game_id = 1001"
        )
    finally:
        con.close()
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    absence = data["timeline"]["absence"]
    assert absence["code"] == "source_failed"
    assert "nicht lesen" in absence["erklaerung"]
    assert data["momentum"]["tore"] == []  # Reihe bleibt, Marker entfallen
    assert data["stadion"] == "Allianz Arena"


def test_kaputte_momentum_zeile_blendet_nur_die_sektion_aus(isolated_data_dir):
    """Unfug-Zelltyp in stats.game_momentum: momentum null, Timeline und
    Seite bleiben intakt."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute("DROP TABLE stats.game_momentum")
        con.execute(
            "CREATE TABLE stats.game_momentum (game_id BIGINT, "
            "minute DOUBLE, wert VARCHAR, datenbasis VARCHAR, quelle VARCHAR)"
        )
        con.execute(
            "INSERT INTO stats.game_momentum VALUES "
            "(1001, 1, 'kaputt', 'schuss_xg', 'sofascore')"
        )
    finally:
        con.close()
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["momentum"] is None
    assert data["timeline"]["data"] is not None


def test_timeline_slot_schema_erzwingt_genau_eines():
    """Absence-Vertrag im Schema (AD-7): weder beides noch keines."""
    import pytest
    from pydantic import ValidationError

    from squadvector_api.main import Absence, TimelineData, TimelineSlot

    with pytest.raises(ValidationError):
        TimelineSlot()
    with pytest.raises(ValidationError):
        TimelineSlot(
            data=TimelineData(events=[]),
            absence=Absence(code="not_covered", erklaerung="x"),
        )


# --- Aufstellungen (Story 2.5) -----------------------------------------------


def test_aufstellungen_data_mit_formation_startelf_bank_und_wechselminute(
    isolated_data_dir,
):
    """Beendetes Spiel mit Lineups: Formation je Team, Startelf mit
    kanonischen Koordinaten und Angriffsrichtung, Bank mit
    Einwechselminute aus stats.game_event (nie aus den Lineups)."""
    _activate(isolated_data_dir)
    slot = _detail(1001).json()["data"]["aufstellungen"]
    assert slot["absence"] is None
    data = slot["data"]
    assert data["formation_heim"] == "4-2-3-1"
    assert data["formation_auswaerts"] == "3-4-3"
    assert data["quelle"] == "transfermarkt"
    heim = {s["player_id"]: s for s in data["startelf_heim"]}
    assert set(heim) == {510, 503, 501, 512}
    kane = heim[501]
    assert (kane["name"], kane["nummer"], kane["kapitaen"]) == (
        "Harry Kane", 9, True,
    )
    assert (kane["x"], kane["y"]) == (47.25, 34.0)
    assert kane["angriffsrichtung"] == "rechts"
    assert kane["position_label"] == "Centre-Forward"
    # Auswaerts gespiegelt: Angriffsrichtung links, x in der rechten Haelfte.
    xhaka = data["startelf_auswaerts"][0]
    assert xhaka["player_id"] == 601
    assert xhaka["angriffsrichtung"] == "links"
    assert xhaka["x"] == 78.75
    # Bank: 504 laut Event 1001_002 in Minute 78 eingewechselt, 610 ohne
    # Wechsel-Event bleibt NULL (nie 0).
    bank_heim = {s["player_id"]: s for s in data["bank_heim"]}
    assert bank_heim[504]["einwechsel_minute"] == 78
    assert bank_heim[504]["name"] == "Thomas Müller"
    bank_gast = {s["player_id"]: s for s in data["bank_auswaerts"]}
    assert bank_gast[610]["einwechsel_minute"] is None


def test_aufstellungen_startelf_ohne_koordinate_bleibt_null(isolated_data_dir):
    """Startelf-Zeile ohne ableitbare Koordinate: x/y null (Restreihe im
    UI), nie eine erfundene Position; Spieler ohne core.player-Zeile
    behaelt die kanonische ID ohne Namen (AR-5)."""
    _activate(isolated_data_dir)
    data = _detail(1001).json()["data"]["aufstellungen"]["data"]
    heim = {s["player_id"]: s for s in data["startelf_heim"]}
    rest = heim[512]
    assert (rest["x"], rest["y"]) == (None, None)
    # Restreihe steht in der Liste hinten (Grafik-Reihenfolge Tor -> Spitze).
    assert data["startelf_heim"][-1]["player_id"] == 512
    torwart = heim[510]
    assert torwart["name"] is None  # kein core.player-Eintrag: Referenz ohne Name


def test_aufstellungen_rating_ist_typisierte_absence(isolated_data_dir):
    """Das Rating je Spieler ist ein typisiertes Absence-Objekt (AR-11):
    Epic 4 fuellt den vorgesehenen Chip-Slot ohne UI-Umbau."""
    _activate(isolated_data_dir)
    data = _detail(1001).json()["data"]["aufstellungen"]["data"]
    for liste in ("startelf_heim", "startelf_auswaerts", "bank_heim", "bank_auswaerts"):
        for spieler in data[liste]:
            assert spieler["rating"]["code"] == "no_prediction"
            assert "SV-Rating folgt" in spieler["rating"]["erklaerung"]


def test_anstehendes_spiel_aufstellungen_no_prediction(isolated_data_dir):
    """Anstehendes Spiel: Absence no_prediction mit Prognose-Text, nie
    eine leere Grafik."""
    _activate(isolated_data_dir)
    slot = _detail(9001).json()["data"]["aufstellungen"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "no_prediction"
    assert "Prognose" in slot["absence"]["erklaerung"]
    assert slot["absence"]["verfuegbar"] is None


def test_beendetes_spiel_ohne_lineups_not_covered_mit_verfuegbar(isolated_data_dir):
    """Beendetes Spiel ohne Lineup-Zeilen: not_covered mit der Zeile
    'Verfügbar: …' (UX-DR3) aus den Ligen mit Lineup-Zeilen im Snapshot."""
    _activate(isolated_data_dir)
    absence = _detail(8106).json()["data"]["aufstellungen"]["absence"]
    assert absence["code"] == "not_covered"
    assert absence["verfuegbar"] == "Verfügbar: Bundesliga 2025/26"


def test_nur_bank_zeilen_sind_absence_mit_verfuegbar(isolated_data_dir):
    """Spiel, dessen Lineup-Zeilen nur Bank sind: nie eine leere Grafik —
    der Slot faellt in not_covered und traegt die Zeile 'Verfügbar: …'
    (UX-DR3), obwohl Zeilen im Bestand existieren."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute(
            "DELETE FROM stats.game_lineup "
            "WHERE game_id = 1001 AND typ = 'startelf'"
        )
    finally:
        con.close()
    response = _detail(1001)
    assert response.status_code == 200
    slot = response.json()["data"]["aufstellungen"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "not_covered"
    assert slot["absence"]["verfuegbar"] == "Verfügbar: Bundesliga 2025/26"


def test_nur_uebersprungene_zeilen_sind_absence_mit_verfuegbar(isolated_data_dir):
    """Alle Lineup-Zeilen ohne Heim/Auswaerts-Zuordnung (werden beim
    Zusammensetzen uebersprungen): der leere Slot ist not_covered mit der
    Zeile 'Verfügbar: …', nie ein leeres Spielfeld."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute(
            "UPDATE stats.game_lineup SET heim = NULL WHERE game_id = 1001"
        )
    finally:
        con.close()
    slot = _detail(1001).json()["data"]["aufstellungen"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "not_covered"
    assert slot["absence"]["verfuegbar"] == "Verfügbar: Bundesliga 2025/26"


def test_alt_snapshot_ohne_lineup_tabelle_degradiert_nur_slot(isolated_data_dir):
    """Alt-Snapshot ohne stats.game_lineup: Absence statt Fehler, der Rest
    der Seite bleibt intakt (kein 500)."""
    _activate(isolated_data_dir, with_lineups=False)
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["aufstellungen"]["data"] is None
    assert data["aufstellungen"]["absence"]["code"] == "not_covered"
    assert data["aufstellungen"]["absence"]["verfuegbar"] is None
    assert data["stadion"] == "Allianz Arena"
    assert len(data["h2h"]) == 5


def test_alt_snapshot_ohne_formationsspalten_behaelt_lineups(isolated_data_dir):
    """core.game ohne die neuen Formationsspalten: der Formation-SELECT ist
    separat abgesichert — die Startelf rendert weiter (Koordinaten kommen
    aus stats.game_lineup), Formationen bleiben null, kein 500."""
    _activate(isolated_data_dir, with_formations=False)
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    slot = data["aufstellungen"]
    assert slot["data"] is not None
    assert slot["data"]["formation_heim"] is None
    assert slot["data"]["formation_auswaerts"] is None
    assert len(slot["data"]["startelf_heim"]) == 4
    assert data["spiel"]["home_goals"] == 2  # Spielkopf intakt


def test_kaputte_lineup_zeile_degradiert_nur_den_slot(isolated_data_dir):
    """Unfug-Typ in stats.game_lineup: Aufstellungen werden source_failed,
    die Seite antwortet 200 und der Rest bleibt intakt."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute(
            "UPDATE stats.game_lineup SET typ = 'unfug' WHERE game_id = 1001"
        )
    finally:
        con.close()
    response = _detail(1001)
    assert response.status_code == 200
    data = response.json()["data"]
    absence = data["aufstellungen"]["absence"]
    assert absence["code"] == "source_failed"
    assert "nicht lesen" in absence["erklaerung"]
    assert data["stadion"] == "Allianz Arena"
    assert data["timeline"]["data"] is not None


def test_unfug_koordinate_wird_null_nie_erfunden(isolated_data_dir):
    """Koordinaten ausserhalb von [0,105]x[0,68] im Bestand: das Paar wird
    null (Restreihe), nie geklemmt serviert oder erfunden (I/O-Matrix)."""
    import duckdb

    _activate(isolated_data_dir)
    con = duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )
    try:
        con.execute(
            "UPDATE stats.game_lineup SET x = 300.0 "
            "WHERE game_id = 1001 AND player_id = 501"
        )
    finally:
        con.close()
    data = _detail(1001).json()["data"]["aufstellungen"]["data"]
    kane = {s["player_id"]: s for s in data["startelf_heim"]}[501]
    assert (kane["x"], kane["y"]) == (None, None)


def test_aufstellungen_slot_schema_erzwingt_genau_eines():
    """Absence-Vertrag im Schema (AD-7): weder beides noch keines."""
    import pytest
    from pydantic import ValidationError

    from squadvector_api.main import Absence, AufstellungenData, AufstellungenSlot

    leer = AufstellungenData(
        formation_heim=None,
        formation_auswaerts=None,
        startelf_heim=[],
        startelf_auswaerts=[],
        bank_heim=[],
        bank_auswaerts=[],
        quelle="transfermarkt",
    )
    with pytest.raises(ValidationError):
        AufstellungenSlot()
    with pytest.raises(ValidationError):
        AufstellungenSlot(
            data=leer, absence=Absence(code="not_covered", erklaerung="x")
        )


# --- Story 10.4: Foto-ID, volle Kategorien in Gruppen, Bild-Vorlagen ---------


def _open_snapshot_db(isolated_data_dir):
    import duckdb

    return duckdb.connect(
        str(isolated_data_dir / "snapshots" / VERSION / "squadvector.duckdb")
    )


def test_aufstellung_foto_id_aus_source_map_player(isolated_data_dir):
    """Ein Startelf-Spieler mit Sofascore-Bruecke traegt die foto_id (die
    Quell-ID, keine URL); ohne Bruecke bleibt sie NULL (Initialen-Avatar)."""
    _activate(isolated_data_dir)
    con = _open_snapshot_db(isolated_data_dir)
    try:
        con.execute(
            "CREATE TABLE core.source_map_player (source VARCHAR, "
            "source_entity_id VARCHAR, canonical_id BIGINT, status VARCHAR, "
            "method VARCHAR, score DOUBLE)"
        )
        con.execute(
            "INSERT INTO core.source_map_player VALUES "
            "('sofascore', '831788', 501, 'auto', 'reep', NULL), "
            # andere Quelle darf die Foto-ID nicht liefern
            "('espn', '42', 503, 'auto', 'fuzzy', 0.9)"
        )
    finally:
        con.close()
    data = _detail(1001).json()["data"]
    startelf = {s["player_id"]: s for s in data["aufstellungen"]["data"]["startelf_heim"]}
    assert startelf[501]["foto_id"] == 831788  # Ganzzahl-ID, keine URL
    assert startelf[503]["foto_id"] is None  # nur espn -> keine Sofascore-Bruecke


def test_alt_snapshot_ohne_source_map_player_foto_id_null(isolated_data_dir):
    """Alt-Snapshot ohne core.source_map_player: foto_id NULL, kein Fehler,
    die Aufstellung rendert unveraendert."""
    _activate(isolated_data_dir)  # Fixture ohne source_map_player
    response = _detail(1001)
    assert response.status_code == 200
    startelf = response.json()["data"]["aufstellungen"]["data"]["startelf_heim"]
    assert startelf  # Aufstellung rendert
    assert all(s["foto_id"] is None for s in startelf)


def test_statistiken_volle_kategorien_in_gruppen(isolated_data_dir):
    """Lang-Tabelle stats.match_stats_kategorie: volle Kategorien in Anzeige-
    Reihenfolge mit Gruppe und Einheit; die nur-Gesamt-Kategorie fehlt im
    Halbzeit-Filter (keine tote Option)."""
    _activate(isolated_data_dir)
    con = _open_snapshot_db(isolated_data_dir)
    try:
        con.execute(
            "CREATE TABLE stats.match_stats_kategorie (game_id BIGINT, "
            "periode VARCHAR, gruppe VARCHAR, gruppe_reihenfolge INTEGER, "
            "kategorie VARCHAR, label VARCHAR, einheit VARCHAR, "
            "ganzzahl BOOLEAN, reihenfolge INTEGER, heim DOUBLE, "
            "auswaerts DOUBLE, quelle VARCHAR)"
        )
        con.execute(
            "INSERT INTO stats.match_stats_kategorie VALUES "
            "(1001,'gesamt','Spielübersicht',0,'ballPossession','Ballbesitz','%',true,0,55,45,'sofascore'),"
            "(1001,'gesamt','Schüsse',1,'shotsOnGoal','Schüsse aufs Tor',NULL,true,1,5,6,'sofascore'),"
            "(1001,'gesamt','Spielübersicht',0,'touchesInOppBox','Ballkontakte',NULL,true,2,20,8,'sofascore'),"
            "(1001,'1hz','Spielübersicht',0,'ballPossession','Ballbesitz','%',true,0,60,40,'sofascore')"
        )
    finally:
        con.close()
    perioden = _detail(1001).json()["data"]["statistiken"]["data"]["perioden"]
    assert [p["periode"] for p in perioden] == ["gesamt", "1hz"]
    # Reihenfolge nach (gruppe_reihenfolge, reihenfolge): ballPossession(0,0),
    # touchesInOppBox(0,2), shotsOnGoal(1,1).
    gesamt = perioden[0]["kategorien"]
    assert [k["kategorie"] for k in gesamt] == [
        "ballPossession", "touchesInOppBox", "shotsOnGoal",
    ]
    bp = gesamt[0]
    assert (bp["gruppe"], bp["einheit"], bp["nachkommastellen"]) == (
        "Spielübersicht", "%", 0,
    )
    # touchesInOppBox liegt nur als Gesamtwert vor: nie in der Halbzeit.
    hz = perioden[1]["kategorien"]
    assert all(k["kategorie"] != "touchesInOppBox" for k in hz)


def test_alt_snapshot_ohne_kategorie_tabelle_faellt_auf_schmale_stats(isolated_data_dir):
    """Alt-Snapshot ohne die Lang-Tabelle: die schmale stats.match_stats
    liefert die sechs Kern-Kategorien weiter, jetzt mit Anzeige-Gruppe."""
    _activate(isolated_data_dir)  # Fixture ohne stats.match_stats_kategorie
    perioden = _detail(1001).json()["data"]["statistiken"]["data"]["perioden"]
    gesamt = {k["kategorie"]: k for k in perioden[0]["kategorien"]}
    assert list(gesamt) == [
        "ballbesitz_pct", "schuesse", "schuesse_aufs_tor", "ecken", "fouls", "xg",
    ]
    assert gesamt["ballbesitz_pct"]["gruppe"] == "Spielübersicht"
    assert gesamt["ballbesitz_pct"]["einheit"] == "%"
    assert gesamt["xg"]["nachkommastellen"] == 2


def test_meta_traegt_bild_templates_aus_parameters(isolated_data_dir):
    """/api/meta reicht die Bild-Hotlink-Vorlagen aus meta.parameters durch
    (AR-12); ohne den Parameter bleibt das Feld null (kein Bruch)."""
    from squadvector_api.main import app

    _activate(isolated_data_dir)
    # Ohne den Parameter: null (Fixture schreibt nur 'competitions').
    ohne = client.get("/api/meta").json()["data"]["bild_templates"]
    assert ohne is None
    con = _open_snapshot_db(isolated_data_dir)
    try:
        con.execute(
            "INSERT INTO meta.parameters VALUES "
            "('bild_templates', '{\"aktiv\": true, "
            "\"spielerfoto\": \"https://api.sofascore.com/api/v1/player/{id}/image\", "
            "\"wappen\": \"https://tmssl.akamaized.net/images/wappen/{groesse}/{id}.png\"}')"
        )
    finally:
        con.close()
    # get_meta liest meta.parameters bei jedem Aufruf frisch aus dem aktiven
    # Snapshot — die neue Zeile ist sofort sichtbar.
    from fastapi.testclient import TestClient

    body = TestClient(app).get("/api/meta").json()
    templates = body["data"]["bild_templates"]
    assert templates["aktiv"] is True
    assert templates["spielerfoto"] == "https://api.sofascore.com/api/v1/player/{id}/image"
    assert "{groesse}" in templates["wappen"]


def _make_kategorie_tabelle(con):
    con.execute(
        "CREATE TABLE stats.match_stats_kategorie (game_id BIGINT, "
        "periode VARCHAR, gruppe VARCHAR, gruppe_reihenfolge INTEGER, "
        "kategorie VARCHAR, label VARCHAR, einheit VARCHAR, "
        "ganzzahl BOOLEAN, reihenfolge INTEGER, heim DOUBLE, "
        "auswaerts DOUBLE, quelle VARCHAR)"
    )


def test_leere_kategorie_tabelle_faellt_auf_schmale_stats(isolated_data_dir):
    """H2: Die Lang-Tabelle existiert (v4-Snapshot), traegt aber 0 Zeilen fuer
    dieses Spiel, waehrend die schmale stats.match_stats die sechs Kern-
    Kategorien haelt — die API faellt auf die schmale Tabelle zurueck statt
    leere Statistiken zu liefern."""
    _activate(isolated_data_dir)
    con = _open_snapshot_db(isolated_data_dir)
    try:
        _make_kategorie_tabelle(con)
        # Zeile fuer ein ANDERES Spiel: fuer 1001 bleibt die Lang-Tabelle leer.
        con.execute(
            "INSERT INTO stats.match_stats_kategorie VALUES "
            "(9999,'gesamt','Spielübersicht',0,'ballPossession','Ballbesitz','%',true,0,50,50,'sofascore')"
        )
    finally:
        con.close()
    perioden = _detail(1001).json()["data"]["statistiken"]["data"]["perioden"]
    gesamt = {k["kategorie"]: k for k in perioden[0]["kategorien"]}
    assert list(gesamt) == [
        "ballbesitz_pct", "schuesse", "schuesse_aufs_tor", "ecken", "fouls", "xg",
    ]


def test_doppelte_kategorie_zeile_degradiert_nur_den_slot(isolated_data_dir):
    """H4: Eine doppelte (periode, kategorie)-Zeile ist kaputter Bestand (das
    DQ-Gate laesst sie nie durch) und wuerde sonst als doppelter Balken
    rendern — der Statistiken-Slot degradiert ehrlich zu source_failed."""
    _activate(isolated_data_dir)
    con = _open_snapshot_db(isolated_data_dir)
    try:
        _make_kategorie_tabelle(con)
        con.execute(
            "INSERT INTO stats.match_stats_kategorie VALUES "
            "(1001,'gesamt','Spielübersicht',0,'ballPossession','Ballbesitz','%',true,0,55,45,'sofascore'),"
            "(1001,'gesamt','Spielübersicht',0,'ballPossession','Ballbesitz','%',true,0,55,45,'sofascore')"
        )
    finally:
        con.close()
    slot = _detail(1001).json()["data"]["statistiken"]
    assert slot["data"] is None
    assert slot["absence"]["code"] == "source_failed"


def test_doppelte_canonical_id_und_review_status_geben_kein_foto(isolated_data_dir):
    """H3: canonical_id ist in core.source_map_player nicht eindeutig. Zwei
    Sofascore-Profile auf denselben kanonischen Spieler sind mehrdeutig und
    geben kein Foto (Initialen-Avatar, ehrlicher als das willkuerlich letzte
    Profil). Ein nur als 'review' gemapptes Profil zaehlt gar nicht mit."""
    _activate(isolated_data_dir)
    con = _open_snapshot_db(isolated_data_dir)
    try:
        con.execute(
            "CREATE TABLE core.source_map_player (source VARCHAR, "
            "source_entity_id VARCHAR, canonical_id BIGINT, status VARCHAR, "
            "method VARCHAR, score DOUBLE)"
        )
        con.execute(
            "INSERT INTO core.source_map_player VALUES "
            # 501: zwei Sofascore-Profile -> mehrdeutig -> kein Foto
            "('sofascore', '111', 501, 'auto', 'reep', NULL), "
            "('sofascore', '222', 501, 'auto', 'reep', NULL), "
            # 503: einzelnes Profil, aber nur review -> nicht auto/manual
            "('sofascore', '333', 503, 'review', 'fuzzy', 0.85)"
        )
    finally:
        con.close()
    startelf = {
        s["player_id"]: s
        for s in _detail(1001).json()["data"]["aufstellungen"]["data"]["startelf_heim"]
    }
    assert startelf[501]["foto_id"] is None  # mehrdeutig -> kein falsches Foto
    assert startelf[503]["foto_id"] is None  # review -> nicht auto/manual


def test_fallback_katalog_deckt_sich_mit_config():
    """M1: Die sechs Kern-Kategorien im API-Fallback _STATS_KATEGORIEN muessen
    in Label und Anzeige-Gruppe deckungsgleich mit configs/domain.yaml sein
    (die sechs sind eine Teilmenge). Bricht bei einer Gruppen-/Label-Drift
    zwischen Config, Pipeline-Bruecke und API-Fallback."""
    from pathlib import Path

    import yaml

    from squadvector_api.main import _STATS_KATEGORIEN
    from squadvector_pipeline.snapshot.match_stats import KATEGORIEN

    domain = yaml.safe_load(
        (Path(__file__).resolve().parents[2] / "configs" / "domain.yaml").read_text(
            "utf-8"
        )
    )
    sektion = domain["statistik_kategorien"]
    gruppen = set(sektion["gruppen"])
    config_je_key = {e["key"]: e for e in sektion["kategorien"]}
    # Spalten-Stamm -> Sofascore-Key aus der Pipeline-Bruecke (schmale Tabelle).
    stamm_zu_key = {stamm: key for key, stamm, _ in KATEGORIEN}
    for stamm, label, gruppe, _einheit, _nk in _STATS_KATEGORIEN:
        assert gruppe in gruppen  # verwaiste Gruppe (Gruppen-Rename) bricht hier
        eintrag = config_je_key[stamm_zu_key[stamm]]
        assert eintrag["name"] == label
        assert eintrag["gruppe"] == gruppe
