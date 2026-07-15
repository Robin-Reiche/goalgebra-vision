"""Momentum-Güte-Lauf (Story 10.3): temporaler Split, Report-Tabelle,
Primaerquelle bleibt der Quell-Graph.

Netzfrei: liest nur die Staging-DB (keine Quelle, kein fetch_json).
"""

import duckdb
import pytest
import yaml
from snapshot_fixtures import GAME_EVENTS_SECTION_YAML, PLAYER_STATS_SECTION_YAML

from squadvector_pipeline.snapshot.momentum_calibration import (
    run_momentum_calibration_step,
)
from squadvector_pipeline.snapshot.momentum_calibration_helpers import (
    pearson,
    spearman,
    vorzeichen_uebereinstimmung,
)

pytestmark = pytest.mark.usefixtures("no_network")

MOMENTUM = yaml.safe_load(GAME_EVENTS_SECTION_YAML)["momentum"]
SPALTEN_KLASSEN = yaml.safe_load(PLAYER_STATS_SECTION_YAML)["spalten_klassen"]


def test_korrelations_primitive():
    assert pearson([1, 2, 3], [2, 4, 6]) == pytest.approx(1.0)
    assert pearson([1, 2, 3], [3, 2, 1]) == pytest.approx(-1.0)
    assert spearman([1, 2, 3], [1, 3, 2]) == pytest.approx(0.5)
    assert vorzeichen_uebereinstimmung([1, -1, 0], [5, -2, 0]) == pytest.approx(1.0)
    assert vorzeichen_uebereinstimmung([1, 1], [1, -1]) == pytest.approx(0.5)


def _staging_db(tmp_path, games):
    """games: list of (game_id, date, season, graph_rows, shot_rows).

    graph_rows: list[(minute, wert)]. shot_rows: list[(minute, heim, xg)] oder
    None (Spiel ohne Schuesse)."""
    tmp_path.mkdir(parents=True, exist_ok=True)
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    try:
        for schema in ("core", "stats"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute(
            "CREATE TABLE core.game (game_id BIGINT, season BIGINT, date DATE)"
        )
        con.execute(
            "CREATE TABLE stats.game_momentum (game_id BIGINT, minute DOUBLE, "
            "wert DOUBLE, datenbasis VARCHAR, quelle VARCHAR)"
        )
        con.execute(
            "CREATE TABLE stats.game_shot (game_id BIGINT, shot_id VARCHAR, "
            "player_id BIGINT, sofascore_player_id VARCHAR, heim BOOLEAN, "
            "minute BIGINT, minute_added BIGINT, sekunde BIGINT, situation VARCHAR, "
            "koerperteil VARCHAR, ergebnis VARCHAR, xg DOUBLE, xgot DOUBLE, "
            "x DOUBLE, y DOUBLE, tor_y DOUBLE, tor_z DOUBLE, "
            "angriffsrichtung VARCHAR, datenbasis VARCHAR, quelle VARCHAR, "
            "endpunkt VARCHAR, abgerufen_am TIMESTAMP)"
        )
        con.execute(
            "CREATE TABLE stats.game_event (game_id BIGINT, event_id VARCHAR, "
            "typ VARCHAR, periode BIGINT, minute BIGINT, minute_added BIGINT, "
            "karten_typ VARCHAR, heim BOOLEAN, club_id BIGINT, player_id BIGINT, "
            "assist_player_id BIGINT, player_in_id BIGINT, quelle VARCHAR, "
            "tor_art VARCHAR)"
        )
        for gid, datum, season, graph_rows, shot_rows in games:
            con.execute(
                "INSERT INTO core.game VALUES (?, ?, ?)", [gid, season, datum]
            )
            for minute, wert in graph_rows:
                con.execute(
                    "INSERT INTO stats.game_momentum VALUES "
                    "(?, ?, ?, 'sofascore_graph', 'sofascore')",
                    [gid, minute, wert],
                )
            for i, (minute, heim, xg) in enumerate(shot_rows or []):
                con.execute(
                    "INSERT INTO stats.game_shot VALUES (?, ?, NULL, NULL, ?, ?, "
                    "NULL, NULL, NULL, NULL, 'goal', ?, NULL, NULL, NULL, NULL, "
                    "NULL, 'rechts', 'mit-xg', 'sofascore', 'shotmap', NULL)",
                    [gid, f"{gid}_{i}", heim, minute, xg],
                )
    finally:
        con.close()
    return db_path


def _graph_reihe(n=90):
    return [(float(m), 5.0 if m < 45 else -5.0) for m in range(1, n + 1)]


def _run(db_path):
    return run_momentum_calibration_step(
        db_path, momentum_config=MOMENTUM, spalten_klassen=SPALTEN_KLASSEN
    )


def _report(db_path):
    con = duckdb.connect(str(db_path), read_only=True)
    try:
        return con.execute(
            "SELECT split, spielzahl, spearman, pearson, "
            "vorzeichen_uebereinstimmung, lag_maximum, parametersatz "
            "FROM stats.momentum_calibration ORDER BY split"
        ).fetchall()
    finally:
        con.close()


def test_report_traegt_train_und_holdout(tmp_path):
    """Temporaler Split: die juengsten Spiele sind Holdout, der Rest Train.
    Beide Splits stehen als eigene Zeile im Report."""
    # 4 Spiele mit Graph UND Schuessen (Schuesse frueh Heim, spaet Auswaerts,
    # damit die schussbasierte Reihe mit dem Graphen korreliert).
    shots = [(20, True, 0.5), (25, True, 0.4), (70, False, 0.5), (75, False, 0.4)]
    games = [
        (g, f"2024-0{i+1}-01", 2024, _graph_reihe(), shots)
        for i, g in enumerate([601, 602, 603, 604])
    ]
    db = _staging_db(tmp_path / "db", games)
    summary = _run(db)
    assert summary["spiele"] == 4
    # holdout_anteil 0.30 von 4 -> 1 Holdout, 3 Train.
    assert summary["holdout"] == 1 and summary["train"] == 3
    report = _report(db)
    splits = {r[0]: r for r in report}
    assert set(splits) == {"train", "holdout"}
    assert splits["train"][1] == 3 and splits["holdout"][1] == 1
    # Parametersatz ist als JSON hinterlegt (Provenienz).
    assert "halbwertszeit_minuten" in splits["train"][6]


def test_primaerquelle_bleibt_unveraendert(tmp_path):
    """Der Report schaltet nichts um: die Graph-Reihen stehen danach
    unveraendert in stats.game_momentum."""
    games = [
        (601, "2024-01-01", 2024, _graph_reihe(), [(20, True, 0.5), (70, False, 0.5)]),
    ]
    db = _staging_db(tmp_path / "db", games)
    _run(db)
    con = duckdb.connect(str(db), read_only=True)
    try:
        anzahl = con.execute(
            "SELECT count(*) FROM stats.game_momentum "
            "WHERE datenbasis = 'sofascore_graph'"
        ).fetchone()[0]
    finally:
        con.close()
    assert anzahl == 90  # unveraendert


def test_spiel_ohne_schuesse_zaehlt_nicht(tmp_path):
    """Ein Spiel mit Graph, aber ohne Schuesse ist kein Kalibrier-Kandidat."""
    games = [
        (601, "2024-01-01", 2024, _graph_reihe(), [(20, True, 0.5), (70, False, 0.5)]),
        (602, "2024-02-01", 2024, _graph_reihe(), None),  # keine Schuesse
    ]
    db = _staging_db(tmp_path / "db", games)
    summary = _run(db)
    assert summary["spiele"] == 1


def test_ohne_kandidaten_bleibt_report_leer(tmp_path):
    """Kein Spiel mit Graph UND Schuessen: der Report bleibt leer, ohne Bruch."""
    games = [(601, "2024-01-01", 2024, _graph_reihe(), None)]
    db = _staging_db(tmp_path / "db", games)
    summary = _run(db)
    assert summary["spiele"] == 0
    assert _report(db) == []
