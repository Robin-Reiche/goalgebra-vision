"""Nutzer-Store (AR-6): Schema, Migrationskette, Writer, read-only-Reader."""

import sqlite3

import pytest

from squadvector_core import userstore
from squadvector_core.text import normalize_name
from squadvector_core.userstore import (
    USERSTORE_VERSION,
    MappingDecision,
    UserStoreError,
    all_decisions,
    connect_for_api,
    insert_decision,
    latest_decisions,
    read_latest_decisions,
    userstore_path,
)


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    return d


def test_connect_for_api_creates_and_migrates(data_dir):
    con = connect_for_api(data_dir)
    try:
        assert userstore_path(data_dir).is_file()
        version = con.execute("PRAGMA user_version").fetchone()[0]
        assert version == USERSTORE_VERSION
        tables = {
            r[0]
            for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
        assert "mapping_decisions" in tables
    finally:
        con.close()


def test_connect_for_api_is_idempotent(data_dir):
    con = connect_for_api(data_dir)
    insert_decision(
        con,
        entity_type="player",
        source="reep",
        source_entity_id="reep_p1",
        action="bestaetigt",
        canonical_id="42",
    )
    con.close()
    # Zweiter Start: keine erneute Migration, Bestand bleibt.
    con = connect_for_api(data_dir)
    try:
        assert len(all_decisions(con)) == 1
    finally:
        con.close()


def test_migration_repairs_crash_state_between_ddl_and_version(data_dir):
    # Simulierter Crash zwischen CREATE TABLE und PRAGMA user_version:
    # Tabelle existiert, user_version blieb 0. Der naechste Start repariert.
    con = sqlite3.connect(userstore_path(data_dir))
    userstore._migrate_to_1(con)
    con.commit()
    con.close()
    con = connect_for_api(data_dir)
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == USERSTORE_VERSION
        insert_decision(
            con,
            entity_type="player",
            source="reep",
            source_entity_id="reep_p1",
            action="abgelehnt",
            canonical_id=None,
        )
        assert len(all_decisions(con)) == 1
    finally:
        con.close()


def test_migration_reruns_over_existing_ddl_without_conflict(data_dir):
    # Zwei Migrationslaeufe ueber vollstaendiger DDL (user_version wieder 0):
    # idempotentes DDL wirft kein "table already exists".
    connect_for_api(data_dir).close()
    con = sqlite3.connect(userstore_path(data_dir))
    con.execute("PRAGMA user_version = 0")
    con.close()
    con = connect_for_api(data_dir)
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == USERSTORE_VERSION
    finally:
        con.close()


def test_connect_for_api_refuses_newer_version(data_dir):
    con = connect_for_api(data_dir)
    con.execute(f"PRAGMA user_version = {USERSTORE_VERSION + 1}")
    con.close()
    with pytest.raises(UserStoreError, match="Schema-Version"):
        connect_for_api(data_dir)


def test_insert_decision_appends_with_audit(data_dir):
    con = connect_for_api(data_dir)
    try:
        decision = insert_decision(
            con,
            entity_type="club",
            source="espn",
            source_entity_id="132",
            action="manuell",
            canonical_id="27",
        )
        assert isinstance(decision, MappingDecision)
        assert decision.id == 1
        assert decision.created_at.endswith("+00:00")
        assert decision.decided_by == "app"
    finally:
        con.close()


def test_insert_decision_validates_action_and_canonical(data_dir):
    con = connect_for_api(data_dir)
    try:
        with pytest.raises(UserStoreError, match="Aktion"):
            insert_decision(
                con,
                entity_type="player",
                source="espn",
                source_entity_id="1",
                action="geloescht",
                canonical_id="2",
            )
        with pytest.raises(UserStoreError, match="kanonische ID"):
            insert_decision(
                con,
                entity_type="player",
                source="espn",
                source_entity_id="1",
                action="bestaetigt",
                canonical_id=None,
            )
        with pytest.raises(UserStoreError, match="keine kanonische ID"):
            insert_decision(
                con,
                entity_type="player",
                source="espn",
                source_entity_id="1",
                action="abgelehnt",
                canonical_id="2",
            )
    finally:
        con.close()


def test_insert_decision_requires_non_empty_key_fields(data_dir):
    con = connect_for_api(data_dir)
    try:
        with pytest.raises(UserStoreError, match="Quelle"):
            insert_decision(
                con,
                entity_type="player",
                source="  ",
                source_entity_id="1",
                action="abgelehnt",
                canonical_id=None,
            )
        with pytest.raises(UserStoreError, match="Quell-ID"):
            insert_decision(
                con,
                entity_type="player",
                source="espn",
                source_entity_id="",
                action="abgelehnt",
                canonical_id=None,
            )
    finally:
        con.close()


def test_update_and_delete_are_blocked_db_side(data_dir):
    # Append-only DB-seitig (Trigger): UPDATE und DELETE brechen hart ab.
    con = connect_for_api(data_dir)
    try:
        insert_decision(
            con,
            entity_type="player",
            source="reep",
            source_entity_id="reep_p1",
            action="abgelehnt",
            canonical_id=None,
        )
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute("UPDATE mapping_decisions SET action = 'manuell'")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute("DELETE FROM mapping_decisions")
        assert len(all_decisions(con)) == 1
    finally:
        con.close()


def test_sqlite_error_on_insert_becomes_userstore_error(data_dir):
    con = connect_for_api(data_dir)
    con.close()
    with pytest.raises(UserStoreError, match="speichern"):
        insert_decision(
            con,
            entity_type="player",
            source="espn",
            source_entity_id="1",
            action="abgelehnt",
            canonical_id=None,
        )


def test_sqlite_error_on_read_becomes_userstore_error(data_dir):
    con = connect_for_api(data_dir)
    con.close()
    with pytest.raises(UserStoreError, match="nicht lesbar"):
        latest_decisions(con)


def test_latest_decision_wins_both_in_audit(data_dir):
    con = connect_for_api(data_dir)
    try:
        insert_decision(
            con,
            entity_type="player",
            source="reep",
            source_entity_id="reep_p1",
            action="bestaetigt",
            canonical_id="42",
        )
        insert_decision(
            con,
            entity_type="player",
            source="reep",
            source_entity_id="reep_p1",
            action="abgelehnt",
            canonical_id=None,
        )
        latest = latest_decisions(con)
        assert latest[("reep", "reep_p1", "player")].action == "abgelehnt"
        assert len(all_decisions(con)) == 2  # append-only: beide im Audit
    finally:
        con.close()


def test_reader_missing_file_is_empty_backchannel(data_dir):
    assert read_latest_decisions(data_dir) == {}


def test_reader_returns_latest_per_key(data_dir):
    con = connect_for_api(data_dir)
    insert_decision(
        con,
        entity_type="game",
        source="espn",
        source_entity_id="704498",
        action="bestaetigt",
        canonical_id="4361261",
    )
    con.close()
    decisions = read_latest_decisions(data_dir)
    assert decisions[("espn", "704498", "game")].canonical_id == "4361261"


def test_reader_refuses_newer_version_with_befund(data_dir):
    con = connect_for_api(data_dir)
    con.execute(f"PRAGMA user_version = {USERSTORE_VERSION + 5}")
    con.close()
    with pytest.raises(UserStoreError, match="App-Version aktualisieren"):
        read_latest_decisions(data_dir)


def test_reader_is_read_only(data_dir):
    connect_for_api(data_dir).close()
    path = userstore_path(data_dir)
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        with pytest.raises(sqlite3.OperationalError):
            con.execute("INSERT INTO mapping_decisions (entity_type) VALUES ('player')")
    finally:
        con.close()


def test_reader_unmigrated_file_is_empty(data_dir):
    # Angelegte, aber nie migrierte Datei (user_version 0): leerer Rueckkanal.
    sqlite3.connect(userstore_path(data_dir)).close()
    assert read_latest_decisions(data_dir) == {}


def test_normalize_name_folds_case_diacritics_and_specials():
    assert normalize_name("FC Bayern München") == "fc bayern munchen"
    assert normalize_name("Saint-Étienne") == "saint etienne"
    assert normalize_name("  O'Neill  Jr. ") == "o neill jr"
    assert normalize_name(None) == ""
    assert normalize_name("") == ""


# --- CV-Analysen (Story 8.1): nicht append-only, echter Lebenszyklus -------


def _v2_store(data_dir):
    """Eine bestehende v2-Datei mit Inhalt: die Migration darf sie nicht kippen."""
    con = connect_for_api(data_dir)
    insert_decision(
        con,
        entity_type="player",
        source="espn",
        source_entity_id="1",
        action="bestaetigt",
        canonical_id="42",
    )
    con.execute("PRAGMA user_version = 2")
    con.execute("DROP TABLE IF EXISTS cv_analysen")
    con.close()


def _insert(con, analyse_id="20260719T221530Z_a3f9c1", **overrides):
    kwargs = dict(
        analyse_id=analyse_id,
        dateiname="spiel.mp4",
        groesse_bytes=1234,
        dauer_s=90.5,
        container_format="mov,mp4,m4a,3gp,3g2,mj2",
    )
    kwargs.update(overrides)
    return userstore.insert_cv_analyse(con, **kwargs)


def test_migration_v2_to_v3_keeps_existing_rows(data_dir):
    _v2_store(data_dir)
    con = connect_for_api(data_dir)
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == USERSTORE_VERSION
        assert len(all_decisions(con)) == 1
        assert userstore.list_cv_analysen(con) == []
    finally:
        con.close()


def test_insert_and_list_cv_analysen(data_dir):
    con = connect_for_api(data_dir)
    try:
        alt = _insert(con, "20260719T220000Z_aaaaaa")
        neu = _insert(con, "20260719T221530Z_bbbbbb")
        assert alt.zustand == userstore.CV_PREFLIGHT_LAEUFT
        ids = [a.analyse_id for a in userstore.list_cv_analysen(con)]
        assert ids == [neu.analyse_id, alt.analyse_id]  # neueste zuerst
        assert userstore.get_cv_analyse(con, alt.analyse_id).dateiname == "spiel.mp4"
        assert userstore.get_cv_analyse(con, "20260719T220000Z_ffffff") is None
    finally:
        con.close()


def test_cv_analyse_zustandsuebergaenge(data_dir):
    con = connect_for_api(data_dir)
    try:
        analyse = _insert(con)
        gewarnt = userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_PREFLIGHT_WARNUNG, befund_json='{"geeignet": false}'
        )
        assert gewarnt.zustand == userstore.CV_PREFLIGHT_WARNUNG
        assert gewarnt.geaendert_utc >= analyse.angelegt_utc
        bestaetigt = userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_PREFLIGHT_BESTAETIGT
        )
        assert bestaetigt.zustand == userstore.CV_PREFLIGHT_BESTAETIGT
        assert bestaetigt.befund_json == '{"geeignet": false}'  # Befund bleibt erhalten
    finally:
        con.close()


def test_cv_analyse_rejects_forbidden_transition(data_dir):
    con = connect_for_api(data_dir)
    try:
        analyse = _insert(con)
        userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_PREFLIGHT_BESTANDEN
        )
        with pytest.raises(UserStoreError, match="Zustandswechsel"):
            userstore.set_cv_analyse_zustand(
                con, analyse.analyse_id, userstore.CV_PREFLIGHT_BESTAETIGT
            )
    finally:
        con.close()


def test_cv_analyse_restart_after_failure_is_allowed(data_dir):
    con = connect_for_api(data_dir)
    try:
        analyse = _insert(con)
        userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_PREFLIGHT_FEHLGESCHLAGEN, grund="kaputt"
        )
        neu = userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_PREFLIGHT_LAEUFT, preflight_job_id="j2"
        )
        assert neu.zustand == userstore.CV_PREFLIGHT_LAEUFT
        assert neu.grund is None  # der alte Grund darf nicht stehen bleiben
        assert neu.preflight_job_id == "j2"
    finally:
        con.close()


def test_delete_cv_analyse_removes_exactly_one_row(data_dir):
    con = connect_for_api(data_dir)
    try:
        _insert(con, "20260719T220000Z_aaaaaa")
        _insert(con, "20260719T221530Z_bbbbbb")
        assert userstore.delete_cv_analyse(con, "20260719T220000Z_aaaaaa") is True
        assert [a.analyse_id for a in userstore.list_cv_analysen(con)] == [
            "20260719T221530Z_bbbbbb"
        ]
        assert userstore.delete_cv_analyse(con, "20260719T220000Z_aaaaaa") is False
    finally:
        con.close()


def test_delete_cv_analyse_loescht_korrekturen_mit(data_dir):
    """Story 8.5: die Roh-Artefakte samt Track-IDs verschwinden beim Loeschen der
    Analyse, die cv_korrektur-Zeilen duerfen nicht verwaist zurueckbleiben."""
    con = connect_for_api(data_dir)
    try:
        _insert(con)
        userstore.setze_cv_korrektur(
            con,
            analyse_id="20260719T221530Z_a3f9c1",
            lauf_utc="2026-07-24T12:00:00+00:00",
            track_id=1,
            neues_team="b",
        )
        assert len(userstore.lies_cv_korrekturen(con, "20260719T221530Z_a3f9c1")) == 1
        assert userstore.delete_cv_analyse(con, "20260719T221530Z_a3f9c1") is True
        assert userstore.lies_cv_korrekturen(con, "20260719T221530Z_a3f9c1") == []
    finally:
        con.close()


def test_cv_analyse_rejects_unknown_zustand(data_dir):
    con = connect_for_api(data_dir)
    try:
        analyse = _insert(con)
        with pytest.raises(UserStoreError, match="Zustand"):
            userstore.set_cv_analyse_zustand(con, analyse.analyse_id, "quatsch")
    finally:
        con.close()


# --- Tracking-Voll-Lauf (Story 8.2): Migration 4 und die neuen Uebergaenge ---


_V3_CV_DDL = """
CREATE TABLE cv_analysen (
    analyse_id        TEXT PRIMARY KEY,
    dateiname         TEXT NOT NULL,
    groesse_bytes     INTEGER NOT NULL,
    dauer_s           REAL NOT NULL,
    container_format  TEXT NOT NULL,
    zustand           TEXT NOT NULL CHECK (zustand IN (
                          'preflight_laeuft', 'preflight_bestanden',
                          'preflight_warnung', 'preflight_bestaetigt',
                          'preflight_fehlgeschlagen')),
    preflight_job_id  TEXT,
    befund_json       TEXT,
    grund             TEXT,
    angelegt_utc      TEXT NOT NULL,
    geaendert_utc     TEXT NOT NULL
)
"""


def _v3_store(data_dir):
    """Eine bestehende v3-Datei mit CV-Zeile (Schema vor Story 8.2)."""
    con = connect_for_api(data_dir)
    con.execute("DROP TABLE cv_analysen")
    con.execute(_V3_CV_DDL)
    con.execute(
        "CREATE INDEX IF NOT EXISTS idx_cv_analysen_angelegt "
        "ON cv_analysen (angelegt_utc DESC)"
    )
    con.execute(
        "INSERT INTO cv_analysen VALUES "
        "('20260719T221530Z_a3f9c1', 'spiel.mp4', 1234, 90.5, 'mp4', "
        "'preflight_bestanden', 'j1', '{\"geeignet\": true}', NULL, "
        "'2026-07-19T22:15:30+00:00', '2026-07-19T22:16:00+00:00')"
    )
    con.execute("PRAGMA user_version = 3")
    con.close()


def test_migration_v3_to_v4_keeps_existing_rows(data_dir):
    """Der Tabellen-Neubau (CHECK-Constraint) darf keine Zeile verlieren."""
    _v3_store(data_dir)
    con = connect_for_api(data_dir)
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == USERSTORE_VERSION
        analysen = userstore.list_cv_analysen(con)
        assert [a.analyse_id for a in analysen] == ["20260719T221530Z_a3f9c1"]
        assert analysen[0].zustand == userstore.CV_PREFLIGHT_BESTANDEN
        assert analysen[0].preflight_job_id == "j1"
        assert analysen[0].befund_json == '{"geeignet": true}'
        assert analysen[0].tracking_job_id is None  # neue Spalte, leer
        # Der Index faellt mit der alten Tabelle und wird neu angelegt.
        namen = [
            row[0]
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type = 'index' AND tbl_name = 'cv_analysen'"
            )
        ]
        assert "idx_cv_analysen_angelegt" in namen
    finally:
        con.close()


def test_migration_3_check_bleibt_eingefroren():
    """Bricht, wenn die CHECK-Liste wieder aus CV_ZUSTAENDE interpoliert wird:
    eine frische v3-Datenbank kennt die Tracking-Zustaende noch nicht."""
    con = sqlite3.connect(":memory:")
    try:
        userstore._migrate_to_3(con)
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO cv_analysen VALUES ('a1', 'spiel.mp4', 1, 1.0, "
                "'mp4', 'tracking_laeuft', NULL, NULL, NULL, 't', 't')"
            )
    finally:
        con.close()


def test_migration_v3_to_v4_widens_check_constraint(data_dir):
    """Der erweiterte CHECK laesst die vier Tracking-Zustaende zu."""
    _v3_store(data_dir)
    con = connect_for_api(data_dir)
    try:
        neu = userstore.set_cv_analyse_zustand(
            con,
            "20260719T221530Z_a3f9c1",
            userstore.CV_TRACKING_LAEUFT,
            tracking_job_id="t1",
        )
        assert neu.zustand == userstore.CV_TRACKING_LAEUFT
        assert neu.tracking_job_id == "t1"
    finally:
        con.close()


@pytest.mark.parametrize(
    "von, nach",
    [
        (userstore.CV_PREFLIGHT_BESTANDEN, userstore.CV_TRACKING_LAEUFT),
        (userstore.CV_TRACKING_LAEUFT, userstore.CV_TRACKING_FERTIG),
        (userstore.CV_TRACKING_LAEUFT, userstore.CV_TRACKING_FEHLGESCHLAGEN),
        (userstore.CV_TRACKING_LAEUFT, userstore.CV_TRACKING_ABGEBROCHEN),
        (userstore.CV_TRACKING_FERTIG, userstore.CV_TRACKING_LAEUFT),
        (userstore.CV_TRACKING_FEHLGESCHLAGEN, userstore.CV_TRACKING_LAEUFT),
        (userstore.CV_TRACKING_ABGEBROCHEN, userstore.CV_TRACKING_LAEUFT),
    ],
)
def test_tracking_uebergaenge_sind_erlaubt(data_dir, von, nach):
    con = connect_for_api(data_dir)
    try:
        analyse = _insert(con)
        con.execute(
            "UPDATE cv_analysen SET zustand = ? WHERE analyse_id = ?",
            (von, analyse.analyse_id),
        )
        neu = userstore.set_cv_analyse_zustand(con, analyse.analyse_id, nach)
        assert neu.zustand == nach
    finally:
        con.close()


def test_tracking_start_aus_preflight_warnung_wirft(data_dir):
    """AD-6: der Voll-Lauf startet erst nach bestandenem oder bestaetigtem Check."""
    con = connect_for_api(data_dir)
    try:
        analyse = _insert(con)
        userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_PREFLIGHT_WARNUNG
        )
        with pytest.raises(UserStoreError, match="nicht vorgesehen"):
            userstore.set_cv_analyse_zustand(
                con, analyse.analyse_id, userstore.CV_TRACKING_LAEUFT
            )
    finally:
        con.close()


def test_tracking_neustart_raeumt_den_alten_grund_weg(data_dir):
    """Der Preflight-Befund gehoert zum Video und bleibt, der Grund nicht."""
    con = connect_for_api(data_dir)
    try:
        analyse = _insert(con)
        userstore.set_cv_analyse_zustand(
            con,
            analyse.analyse_id,
            userstore.CV_PREFLIGHT_BESTANDEN,
            befund_json='{"geeignet": true}',
        )
        userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_TRACKING_LAEUFT, tracking_job_id="t1"
        )
        userstore.set_cv_analyse_zustand(
            con,
            analyse.analyse_id,
            userstore.CV_TRACKING_FEHLGESCHLAGEN,
            grund="Objekterkennung fand keine Spieler.",
        )
        neu = userstore.set_cv_analyse_zustand(
            con, analyse.analyse_id, userstore.CV_TRACKING_LAEUFT, tracking_job_id="t2"
        )
        assert neu.grund is None
        assert neu.tracking_job_id == "t2"
        assert neu.befund_json == '{"geeignet": true}'
    finally:
        con.close()


# --- Story 8.5: manuelle Team-Korrekturen -----------------------------------


def _v4_store(data_dir):
    """Eine bestehende v4-Datei mit CV-Zeile, ohne cv_korrektur (Stand vor 8.5).

    Der Weg ueber connect_for_api plus Ruecksetzen ist einfacher als ein
    handgeschriebenes DDL: das cv_analysen-Schema aendert sich zwischen v4 und
    v5 nicht, nur die additive cv_korrektur-Tabelle kommt hinzu.
    """
    con = connect_for_api(data_dir)
    _insert(con)
    con.execute("DROP TABLE cv_korrektur")
    con.execute("PRAGMA user_version = 4")
    con.close()


def test_migration_v4_to_v5_keeps_existing_rows(data_dir):
    """Die additive Migration legt cv_korrektur an, ohne cv_analysen zu ruehren."""
    _v4_store(data_dir)
    con = connect_for_api(data_dir)
    try:
        assert con.execute("PRAGMA user_version").fetchone()[0] == USERSTORE_VERSION
        analysen = userstore.list_cv_analysen(con)
        assert [a.analyse_id for a in analysen] == ["20260719T221530Z_a3f9c1"]
        assert analysen[0].zustand == userstore.CV_PREFLIGHT_LAEUFT
        # cv_korrektur existiert jetzt und ist leer.
        assert userstore.lies_cv_korrekturen(con, "20260719T221530Z_a3f9c1") == []
    finally:
        con.close()


def test_migration_5_check_bleibt_eingefroren():
    """Der CHECK ('a','b') ist ein eingefrorenes Literal: ein fremdes Team bricht."""
    con = sqlite3.connect(":memory:")
    try:
        userstore._migrate_to_5(con)
        with pytest.raises(sqlite3.IntegrityError):
            con.execute(
                "INSERT INTO cv_korrektur VALUES ('a1', 'lauf', 5, 'c', 't', 't')"
            )
    finally:
        con.close()


def test_cv_korrektur_round_trip(data_dir):
    con = connect_for_api(data_dir)
    try:
        gesetzt = userstore.setze_cv_korrektur(
            con,
            analyse_id="20260719T221530Z_a3f9c1",
            lauf_utc="2026-07-24T00:00:00+00:00",
            track_id=7,
            neues_team="b",
        )
        assert gesetzt.neues_team == "b"
        assert gesetzt.track_id == 7
        gelesen = userstore.lies_cv_korrekturen(con, "20260719T221530Z_a3f9c1")
        assert len(gelesen) == 1
        assert gelesen[0].neues_team == "b"
        # Eine andere Analyse sieht die Korrektur nicht.
        assert userstore.lies_cv_korrekturen(con, "20260719T221530Z_bbbbbb") == []
        geloescht = userstore.loesche_cv_korrektur(
            con,
            analyse_id="20260719T221530Z_a3f9c1",
            lauf_utc="2026-07-24T00:00:00+00:00",
            track_id=7,
        )
        assert geloescht is True
        assert userstore.lies_cv_korrekturen(con, "20260719T221530Z_a3f9c1") == []
        # Erneutes Loeschen meldet False (keine Zeile getroffen).
        assert (
            userstore.loesche_cv_korrektur(
                con,
                analyse_id="20260719T221530Z_a3f9c1",
                lauf_utc="2026-07-24T00:00:00+00:00",
                track_id=7,
            )
            is False
        )
    finally:
        con.close()


def test_cv_korrektur_upsert_ueberschreibt_team(data_dir):
    """Ein zweites Setzen desselben Tracks aendert neues_team und geaendert_utc,
    der angelegt_utc-Stempel bleibt der erste, es entsteht keine zweite Zeile."""
    con = connect_for_api(data_dir)
    try:
        erst = userstore.setze_cv_korrektur(
            con, analyse_id="20260719T221530Z_a3f9c1", lauf_utc="L", track_id=3, neues_team="a"
        )
        zweit = userstore.setze_cv_korrektur(
            con, analyse_id="20260719T221530Z_a3f9c1", lauf_utc="L", track_id=3, neues_team="b"
        )
        assert zweit.neues_team == "b"
        assert zweit.angelegt_utc == erst.angelegt_utc
        assert zweit.geaendert_utc >= erst.geaendert_utc
        assert len(userstore.lies_cv_korrekturen(con, "20260719T221530Z_a3f9c1")) == 1
    finally:
        con.close()


def test_cv_korrektur_lehnt_fremdes_team_ab(data_dir):
    con = connect_for_api(data_dir)
    try:
        with pytest.raises(UserStoreError, match="Unbekanntes Team"):
            userstore.setze_cv_korrektur(
                con,
                analyse_id="20260719T221530Z_a3f9c1",
                lauf_utc="L",
                track_id=1,
                neues_team="c",
            )
    finally:
        con.close()
