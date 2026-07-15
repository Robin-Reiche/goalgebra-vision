"""Feature-Views je Positionsgruppe (Story 10.2): Anlage, Leakage-Sperre, xG-Filter."""

import duckdb
import pytest
import yaml
from snapshot_fixtures import PLAYER_STATS_SECTION_YAML

from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.feature_views import (
    pruefe_feature_leakage,
    run_feature_views_step,
    validate_feature_views_config,
)
from squadvector_pipeline.snapshot.player_stats import _create_tables

_SECTIONS = yaml.safe_load(PLAYER_STATS_SECTION_YAML)
POSITIONSGRUPPEN = _SECTIONS["positionsgruppen"]
FEATURE_VIEWS = _SECTIONS["feature_views"]
SPERRLISTE = [str(s) for s in FEATURE_VIEWS["sperrliste"]]


def _db(tmp_path, rows=None):
    """Staging-DB mit player_match_stats (real angelegt) plus optionalen Zeilen."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("stats", "ml"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        _create_tables(con)
        for row in rows or []:
            con.execute(
                "INSERT INTO stats.player_match_stats "
                "(game_id, player_id, competition_id, season, positionsgruppe, "
                "datenbasis, paesse_gesamt, paesse_angekommen, zweikaempfe_gewonnen, "
                "zweikaempfe_verloren, ballkontakte, xg, xa, quelle) "
                "VALUES (?, ?, 'L1', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'sofascore')",
                row,
            )
    finally:
        con.close()
    return db_path


def test_feature_views_werden_angelegt_und_sperre_besteht(tmp_path):
    db_path = _db(tmp_path / "db")
    summary = run_feature_views_step(db_path, POSITIONSGRUPPEN, FEATURE_VIEWS)
    assert summary["gruppen"] == 8
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        views = {
            r[0]
            for r in con.execute(
                "SELECT view_name FROM duckdb_views() WHERE lower(schema_name) = 'ml'"
            ).fetchall()
        }
    finally:
        con.close()
    assert "feature_base" in views
    assert "feature_om" in views  # je Positionsgruppe eine View
    assert "feature_report" in views


def test_leakage_sperre_bricht_bei_rating_ref(tmp_path):
    db_path = _db(tmp_path / "db")
    run_feature_views_step(db_path, POSITIONSGRUPPEN, FEATURE_VIEWS)
    con = duckdb.connect(str(db_path))
    try:
        # Eine boesartige View joint die getrennte Rating-Tabelle.
        con.execute(
            "CREATE VIEW ml.leck_rating AS "
            "SELECT b.game_id, r.rating FROM ml.feature_base b "
            "JOIN stats.player_match_rating_ref r USING (game_id, player_id)"
        )
        with pytest.raises(SnapshotError, match="player_match_rating_ref"):
            pruefe_feature_leakage(con, SPERRLISTE)
    finally:
        con.close()


def test_leakage_sperre_bricht_bei_sperrlisten_spalte(tmp_path):
    db_path = _db(tmp_path / "db")
    con = duckdb.connect(str(db_path))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS core")
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, home_goals BIGINT, away_goals BIGINT)"
        )
        con.execute(
            "CREATE VIEW ml.leck_ergebnis AS "
            "SELECT p.game_id, g.home_goals FROM stats.player_match_stats p "
            "JOIN core.game g USING (game_id)"
        )
        with pytest.raises(SnapshotError, match="home_goals"):
            pruefe_feature_leakage(con, SPERRLISTE)
    finally:
        con.close()


def test_unter_rating_minuten_ist_keine_leakage(tmp_path):
    """Die Sperr-Groesse 'rating' darf 'unter_rating_minuten' nicht falsch treffen
    (Identifier-Grenzen im Regex). Die View baut regelkonform ueber feature_base
    (das die Spalte fuehrt), nicht direkt auf stats.*."""
    db_path = _db(tmp_path / "db")
    run_feature_views_step(db_path, POSITIONSGRUPPEN, FEATURE_VIEWS)
    con = duckdb.connect(str(db_path))
    try:
        con.execute(
            "CREATE VIEW ml.harmlos AS "
            "SELECT game_id, unter_rating_minuten FROM ml.feature_base"
        )
        pruefe_feature_leakage(con, SPERRLISTE)  # kein Fehler
    finally:
        con.close()


def test_leakage_sperre_bricht_bei_transitivem_leck_ueber_fremdschema(tmp_path):
    """M2: eine ml-View, die rating_ref ueber eine Zwischen-View in einem ANDEREN
    Schema hereinholt und die Spalte wegaliast, faellt am Struktur-Beweis — der
    Inhalts-Scan allein saehe die Zwischen-View nicht."""
    db_path = _db(tmp_path / "db")
    run_feature_views_step(db_path, POSITIONSGRUPPEN, FEATURE_VIEWS)
    con = duckdb.connect(str(db_path))
    try:
        con.execute("CREATE SCHEMA IF NOT EXISTS core")
        # Zwischen-View in core: zieht das Rating und aliast es weg, sodass in der
        # ml-View weder 'rating' noch 'player_match_rating_ref' als Text steht.
        con.execute(
            "CREATE VIEW core.zwischen AS "
            "SELECT game_id, rating AS wert FROM stats.player_match_rating_ref"
        )
        con.execute(
            "CREATE VIEW ml.leck_transitiv AS SELECT game_id, wert FROM core.zwischen"
        )
        with pytest.raises(SnapshotError, match="core.zwischen"):
            pruefe_feature_leakage(con, SPERRLISTE)
    finally:
        con.close()


def test_leakage_sperre_bricht_bei_direktem_stats_zugriff(tmp_path):
    """M2: eine ml-View (ausser feature_base), die direkt auf stats.* zugreift
    statt ueber feature_base, faellt am Struktur-Beweis — auch ohne verbotene
    Spalte."""
    db_path = _db(tmp_path / "db")
    run_feature_views_step(db_path, POSITIONSGRUPPEN, FEATURE_VIEWS)
    con = duckdb.connect(str(db_path))
    try:
        con.execute(
            "CREATE VIEW ml.direkt AS SELECT game_id, tore FROM stats.player_match_stats"
        )
        with pytest.raises(SnapshotError, match="player_match_stats"):
            pruefe_feature_leakage(con, SPERRLISTE)
    finally:
        con.close()


def test_xg_filter_greift_ohne_xg_zeilen_fallen_raus(tmp_path):
    db_path = _db(
        tmp_path / "db",
        rows=[
            # [game_id, player_id, season, gruppe, datenbasis, pg, pa, zg, zv, ball, xg, xa]
            [1, 10, 2024, "OM", "mit-xg", 50, 44, 5, 3, 60, 0.4, 0.2],
            [2, 11, 2021, "OM", "ohne-xg", 40, 30, 4, 4, 55, None, None],
        ],
    )
    run_feature_views_step(db_path, POSITIONSGRUPPEN, FEATURE_VIEWS)
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        om = con.execute('SELECT player_id, datenbasis FROM ml."feature_om"').fetchall()
        report = con.execute(
            "SELECT sum(ausgeschlossen_ohne_xg), sum(gesamt) FROM ml.feature_report "
            "WHERE positionsgruppe = 'OM'"
        ).fetchone()
    finally:
        con.close()
    # Nur die mit-xg-Zeile ist in der Gruppen-View, die ohne-xg-Zeile ist raus.
    assert om == [(10, "mit-xg")]
    # Ueber beide Pools (Saisons): 1 ohne-xg ausgeschlossen von 2 gesamt.
    assert report == (1, 2)


def test_validate_feature_views_config_verlangt_sperrliste():
    with pytest.raises(SnapshotError, match="sperrliste"):
        validate_feature_views_config({"feature_views": {"sperrliste": []}})
