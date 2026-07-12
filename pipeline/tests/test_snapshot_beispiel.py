"""Beispiel-Fixierung (Story 2.6): Fixierungs-Logik, Config-Validierung,
Build-Einhaengung — alles netzfrei gegen synthetische Fixtures."""

import json
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pytest
from snapshot_fixtures import domain_yaml, seed_mapping_raw

from squadvector_pipeline.cli import main
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot.beispiel import (
    load_beispiel_config,
    run_beispiel_step,
)
from squadvector_pipeline.snapshot.build import build_snapshot

pytestmark = pytest.mark.usefixtures("no_network")


BEISPIEL_YAML = """\
live:
  game_id: 1001
  minute:
    period: 2
    minute: 63
anstehend:
  - game_id: 1002
"""


def _write_config(tmp_path, text=BEISPIEL_YAML) -> Path:
    path = tmp_path / "beispiel_fixierung.yaml"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def staging_db(tmp_path):
    """Kleine Staging-DB: zwei beendete Spiele mit Panels.

    Spiel 1001 (das live-Ziel) traegt Tore in Minute 20 (heim), 56
    (auswaerts) und 78 (heim) — Endstand 2:1, Zwischenstand zur Minute 63
    also 1:1. Spiel 1002 (das anstehend-Ziel) traegt je eine Zeile in allen
    Panel-Tabellen.
    """
    db_path = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db_path))
    for schema in ("core", "stats"):
        con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
    con.execute(
        "CREATE TABLE core.game (game_id BIGINT, status VARCHAR, "
        "home_goals BIGINT, away_goals BIGINT, "
        "home_formation VARCHAR, away_formation VARCHAR, "
        "minute_period BIGINT, minute BIGINT, minute_added BIGINT)"
    )
    con.execute(
        "INSERT INTO core.game VALUES "
        "(1001, 'beendet', 2, 1, '4-4-2', '4-2-3-1', NULL, NULL, NULL), "
        "(1002, 'beendet', 0, 3, '4-4-2', '3-5-2', NULL, NULL, NULL)"
    )
    con.execute(
        "CREATE TABLE stats.game_event (game_id BIGINT, event_id VARCHAR, "
        "typ VARCHAR, periode BIGINT, minute BIGINT, minute_added BIGINT, "
        "heim BOOLEAN)"
    )
    con.execute(
        "INSERT INTO stats.game_event VALUES "
        "(1001, 'e1', 'tor', 1, 20, NULL, TRUE), "
        # Nachspielzeit-Tupel (45+2): flache Minute 45 bleibt unter 63.
        "(1001, 'e2', 'karte', 1, 45, 2, FALSE), "
        "(1001, 'e3', 'tor', 2, 56, NULL, FALSE), "
        "(1001, 'e4', 'wechsel', 2, 63, NULL, TRUE), "
        "(1001, 'e5', 'tor', 2, 78, NULL, TRUE), "
        "(1001, 'e6', 'karte', 2, 90, 3, FALSE), "
        "(1002, 'e1', 'tor', 1, 10, NULL, FALSE)"
    )
    con.execute(
        "CREATE TABLE stats.game_momentum (game_id BIGINT, minute DOUBLE, "
        "wert DOUBLE, quelle VARCHAR)"
    )
    con.executemany(
        "INSERT INTO stats.game_momentum VALUES (?, ?, ?, 'eigene-berechnung')",
        [[1001, float(m), 0.5] for m in range(1, 91)] + [[1002, 10.0, -0.5]],
    )
    con.execute(
        "CREATE TABLE stats.match_stats (game_id BIGINT, periode VARCHAR, "
        "schuesse_heim BIGINT)"
    )
    con.execute(
        "INSERT INTO stats.match_stats VALUES "
        "(1001, 'gesamt', 12), (1001, '1hz', 5), (1001, '2hz', 7), "
        "(1002, 'gesamt', 3)"
    )
    con.execute(
        "CREATE TABLE stats.game_lineup (game_id BIGINT, player_id BIGINT, "
        "typ VARCHAR)"
    )
    con.execute(
        "INSERT INTO stats.game_lineup VALUES "
        "(1001, 7, 'startelf'), (1001, 8, 'bank'), (1002, 9, 'startelf')"
    )
    con.close()
    return db_path


def _config(live_id=1001, anstehend_ids=(1002,), minute=None):
    return {
        "live": {
            "game_id": live_id,
            "minute": minute or {"period": 2, "minute": 63, "added": None},
        },
        "anstehend": list(anstehend_ids),
    }


def test_live_fixierung_kappt_datenstand_konsistent(staging_db):
    summary = run_beispiel_step(staging_db, _config())
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        row = con.execute(
            "SELECT status, home_goals, away_goals, minute_period, minute, "
            "minute_added, home_formation FROM core.game WHERE game_id = 1001"
        ).fetchone()
        # Zwischenstand aus den Events bis Minute 63 (Tore 20 heim, 56
        # auswaerts), nie der Endstand 2:1.
        assert row == ("live", 1, 1, 2, 63, None, "4-4-2")
        events = con.execute(
            "SELECT event_id FROM stats.game_event WHERE game_id = 1001 "
            "ORDER BY event_id"
        ).fetchall()
        # e5 (78) und e6 (90+3) sind nach der Minute; das 45+2-Tupel bleibt.
        assert [e[0] for e in events] == ["e1", "e2", "e3", "e4"]
        assert con.execute(
            "SELECT max(minute) FROM stats.game_momentum WHERE game_id = 1001"
        ).fetchone()[0] == 63.0
        assert con.execute(
            "SELECT count(*) FROM stats.match_stats WHERE game_id = 1001"
        ).fetchone()[0] == 0
        # Aufstellungen bleiben (live zeigt reale Aufstellungen, Story 2.5).
        assert con.execute(
            "SELECT count(*) FROM stats.game_lineup WHERE game_id = 1001"
        ).fetchone()[0] == 2
    finally:
        con.close()
    live_eintrag = next(s for s in summary["spiele"] if s["game_id"] == 1001)
    assert live_eintrag["ziel_status"] == "live"
    assert live_eintrag["minute"] == {"period": 2, "minute": 63, "added": None}
    assert live_eintrag["zwischenstand"] == {"heim": 1, "auswaerts": 1}


def test_live_fixierung_in_der_ersten_halbzeit(staging_db):
    """Kappung zur Minute 30 (1. Halbzeit): alle Periode-2-Events fallen weg,
    der Zwischenstand ist 1:0."""
    run_beispiel_step(
        staging_db, _config(minute={"period": 1, "minute": 30, "added": None})
    )
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        assert con.execute(
            "SELECT home_goals, away_goals, minute_period, minute "
            "FROM core.game WHERE game_id = 1001"
        ).fetchone() == (1, 0, 1, 30)
        assert con.execute(
            "SELECT count(*) FROM stats.game_event WHERE game_id = 1001"
        ).fetchone()[0] == 1  # nur e1 (Minute 20)
    finally:
        con.close()


def test_live_fixierung_mit_added_tupel(staging_db):
    """Nachspielzeit-Fixierung 90+3 (2. HZ): das 90+3-Event bleibt, ein
    90+5-Event faellt, minute_added landet in core.game, Momentum kappt
    auf der flachen Achse bei 93."""
    con = duckdb.connect(str(staging_db))
    con.execute(
        "INSERT INTO stats.game_event VALUES (1001, 'e7', 'karte', 2, 90, 5, TRUE)"
    )
    con.executemany(
        "INSERT INTO stats.game_momentum VALUES (?, ?, ?, 'eigene-berechnung')",
        [[1001, 93.0, 0.5], [1001, 94.0, 0.5]],
    )
    con.close()
    summary = run_beispiel_step(
        staging_db, _config(minute={"period": 2, "minute": 90, "added": 3})
    )
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        row = con.execute(
            "SELECT status, home_goals, away_goals, minute_period, minute, "
            "minute_added FROM core.game WHERE game_id = 1001"
        ).fetchone()
        # Alle Tore liegen vor 90+3: der Zwischenstand ist hier der Endstand.
        assert row == ("live", 2, 1, 2, 90, 3)
        events = con.execute(
            "SELECT event_id FROM stats.game_event WHERE game_id = 1001 "
            "ORDER BY event_id"
        ).fetchall()
        # e6 (90+3) bleibt (added zaehlt innerhalb der Minute), e7 (90+5) faellt.
        assert [e[0] for e in events] == ["e1", "e2", "e3", "e4", "e5", "e6"]
        assert con.execute(
            "SELECT max(minute) FROM stats.game_momentum WHERE game_id = 1001"
        ).fetchone()[0] == 93.0
    finally:
        con.close()
    live_eintrag = next(s for s in summary["spiele"] if s["game_id"] == 1001)
    assert live_eintrag["minute"] == {"period": 2, "minute": 90, "added": 3}


def test_momentum_kappt_in_periode_1_ohne_added(staging_db):
    """Momentum-Grenze: eine 45+2-Fixierung (1. HZ) kappt Momentum bei der
    flachen Minute 45 OHNE added — Punkte 46/47 koennten aus geloeschten
    Events der 2. Halbzeit stammen. Das 45+2-Event selbst bleibt."""
    run_beispiel_step(
        staging_db, _config(minute={"period": 1, "minute": 45, "added": 2})
    )
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        assert con.execute(
            "SELECT max(minute) FROM stats.game_momentum WHERE game_id = 1001"
        ).fetchone()[0] == 45.0
        events = con.execute(
            "SELECT event_id FROM stats.game_event WHERE game_id = 1001 "
            "ORDER BY event_id"
        ).fetchall()
        assert [e[0] for e in events] == ["e1", "e2"]
        assert con.execute(
            "SELECT home_goals, away_goals, minute_period, minute, minute_added "
            "FROM core.game WHERE game_id = 1001"
        ).fetchone() == (1, 0, 1, 45, 2)
    finally:
        con.close()


def test_anstehend_fixierung_entfernt_panels(staging_db):
    summary = run_beispiel_step(staging_db, _config())
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        row = con.execute(
            "SELECT status, home_goals, away_goals, minute_period, minute, "
            "minute_added, home_formation, away_formation "
            "FROM core.game WHERE game_id = 1002"
        ).fetchone()
        assert row == ("anstehend", None, None, None, None, None, None, None)
        for table in (
            "stats.game_event",
            "stats.match_stats",
            "stats.game_momentum",
            "stats.game_lineup",
        ):
            assert con.execute(
                f"SELECT count(*) FROM {table} WHERE game_id = 1002"
            ).fetchone()[0] == 0
    finally:
        con.close()
    assert {"game_id": 1002, "ziel_status": "anstehend"} in summary["spiele"]


def test_unbekannte_anstehend_id_warnt_und_ueberspringt(staging_db, caplog):
    """Anstehend-Skips allein bleiben Warnungen: das live-Spiel ist fixiert,
    der Build laeuft durch."""
    config = _config(anstehend_ids=(1002, 888888))
    with caplog.at_level("WARNING", logger="squadvector.snapshot"):
        summary = run_beispiel_step(staging_db, config)
    assert summary["uebersprungen"] == [888888]
    assert [s["game_id"] for s in summary["spiele"]] == [1001, 1002]
    warnungen = [r.message for r in caplog.records if r.levelname == "WARNING"]
    assert any("888888" in w and "uebersprungen" in w for w in warnungen)


def test_unbekannte_live_id_bricht_den_build_ab(staging_db, caplog):
    """Aggregat-Guard: ohne fixiertes live-Spiel gibt es keinen Belegfall —
    der --beispiel-Build schlaegt laut fehl statt still durchzulaufen."""
    with caplog.at_level("WARNING", logger="squadvector.snapshot"):
        with pytest.raises(SnapshotError, match="konnte nicht fixiert werden"):
            run_beispiel_step(staging_db, _config(live_id=999999))
    warnungen = [r.message for r in caplog.records if r.levelname == "WARNING"]
    assert any("999999" in w and "uebersprungen" in w for w in warnungen)
    # Der Bestand ist unangetastet (der Abbruch verwirft die Staging-DB).
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        assert con.execute(
            "SELECT status FROM core.game WHERE game_id = 1001"
        ).fetchone()[0] == "beendet"
    finally:
        con.close()


def test_live_ohne_events_bricht_den_build_ab(staging_db, caplog):
    """Datenstand-first: live braucht In-Spiel-Daten — ohne Events wird die
    live-Fixierung uebersprungen (Warnung) und der Aggregat-Guard bricht ab."""
    con = duckdb.connect(str(staging_db))
    con.execute("DELETE FROM stats.game_event WHERE game_id = 1001")
    con.close()
    with caplog.at_level("WARNING", logger="squadvector.snapshot"):
        with pytest.raises(SnapshotError, match="konnte nicht fixiert werden"):
            run_beispiel_step(staging_db, _config())
    warnungen = [r.message for r in caplog.records if r.levelname == "WARNING"]
    assert any("keine Events bis zur fixierten Minute" in w for w in warnungen)
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        assert con.execute(
            "SELECT status, home_goals FROM core.game WHERE game_id = 1001"
        ).fetchone() == ("beendet", 2)
    finally:
        con.close()


def test_live_ohne_events_bis_zur_minute_bricht_den_build_ab(staging_db, caplog):
    """Verbleibende-Events-Gate: massgeblich ist der Bestand NACH der
    Kappung — zur Minute 5 bliebe kein Event uebrig, es entsteht nie ein
    live-Spiel mit leerer Timeline."""
    with caplog.at_level("WARNING", logger="squadvector.snapshot"):
        with pytest.raises(SnapshotError, match="konnte nicht fixiert werden"):
            run_beispiel_step(
                staging_db,
                _config(minute={"period": 1, "minute": 5, "added": None}),
            )
    warnungen = [r.message for r in caplog.records if r.levelname == "WARNING"]
    assert any("keine Events bis zur fixierten Minute" in w for w in warnungen)
    # Nichts gekappt: alle sechs Events von Spiel 1001 stehen noch.
    con = duckdb.connect(str(staging_db), read_only=True)
    try:
        assert con.execute(
            "SELECT count(*) FROM stats.game_event WHERE game_id = 1001"
        ).fetchone()[0] == 6
        assert con.execute(
            "SELECT status FROM core.game WHERE game_id = 1001"
        ).fetchone()[0] == "beendet"
    finally:
        con.close()


def test_config_valide(tmp_path):
    config = load_beispiel_config(_write_config(tmp_path))
    assert config == {
        "live": {"game_id": 1001, "minute": {"period": 2, "minute": 63, "added": None}},
        "anstehend": [1002],
    }


@pytest.mark.parametrize(
    ("text", "muster"),
    [
        ("[1, 2]", "erwartet ein Mapping"),
        ("live: {game_id: 1}\n", "live.minute"),
        (
            "live: {game_id: 1, minute: {period: 2, minute: 63}}\n",
            "anstehend",
        ),
        ("anstehend:\n  - game_id: 2\n", "'live' fehlt"),
        (
            "live: {game_id: 1, minute: {period: 2, minute: 63}}\n"
            "anstehend: []\n",
            "nicht-leere Liste",
        ),
        (
            "live: {game_id: 0, minute: {period: 2, minute: 63}}\n"
            "anstehend:\n  - game_id: 2\n",
            "positive Ganzzahl",
        ),
        (
            "live: {game_id: 1, minute: {period: 3, minute: 63}}\n"
            "anstehend:\n  - game_id: 2\n",
            "period muss 1 oder 2",
        ),
        (
            # bool ist nie eine Periode, auch wenn True == 1 gilt.
            "live: {game_id: 1, minute: {period: true, minute: 30}}\n"
            "anstehend:\n  - game_id: 2\n",
            "period muss 1 oder 2",
        ),
        (
            # Mehrdeutigkeits-Zone: flach 46-49 ist von der
            # 1.-HZ-Nachspielzeit nicht unterscheidbar.
            "live: {game_id: 1, minute: {period: 2, minute: 47}}\n"
            "anstehend:\n  - game_id: 2\n",
            "ab Minute 50",
        ),
        (
            # minute + added ueber der Unfug-Grenze der Pipeline (130).
            "live: {game_id: 1, minute: {period: 2, minute: 90, added: 41}}\n"
            "anstehend:\n  - game_id: 2\n",
            "MAX_MINUTE",
        ),
        (
            # Flache Minuten: Minute 63 liegt nie in Periode 1.
            "live: {game_id: 1, minute: {period: 1, minute: 63}}\n"
            "anstehend:\n  - game_id: 2\n",
            "zwischen 1 und 45",
        ),
        (
            # added nur am Periodenende (45 bzw. 90).
            "live: {game_id: 1, minute: {period: 2, minute: 63, added: 2}}\n"
            "anstehend:\n  - game_id: 2\n",
            "Periodenende",
        ),
        (
            "live: {game_id: 1, minute: {period: 2, minute: 63}}\n"
            "anstehend:\n  - game_id: 1\n",
            "gleichzeitig live und anstehend",
        ),
        (
            "live: {game_id: 1, minute: {period: 2, minute: 63}}\n"
            "anstehend:\n  - game_id: 2\n  - game_id: 2\n",
            "doppelte game_ids",
        ),
        (
            "live: {game_id: 1, minute: {period: 2, minute: 63}}\n"
            "anstehend:\n  - game_id: 2\nextra: 1\n",
            "unbekannte",
        ),
    ],
)
def test_config_kaputt_deutsche_meldung(tmp_path, text, muster):
    with pytest.raises(SnapshotError, match=muster):
        load_beispiel_config(_write_config(tmp_path, text))


def test_config_fehlt_deutsche_meldung(tmp_path):
    with pytest.raises(SnapshotError, match="fehlt oder ist nicht lesbar"):
        load_beispiel_config(tmp_path / "gibts-nicht.yaml")


# --- Build-Einhaengung: regulaer unberuehrt, --beispiel fixiert ---


@pytest.fixture
def build_env(tmp_path, monkeypatch):
    """Voller Build-Unterbau (Muster test_snapshot_build): Configs, Inventur,
    Mapping-Roh-Bestand — netzfrei."""
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "domain.yaml").write_text(domain_yaml(keep_last=5), encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    seed_mapping_raw(data_dir)
    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {
            "run_id": "r1",
            "source": "clubelo",
            "status": "ok",
            "started_at": now,
            "finished_at": now,
        }
    )
    store.record_coverage(
        [
            {
                "run_id": "r1",
                "source": "clubelo",
                "league": "GER-Bundesliga",
                "season": 2024,
                "reader": "read_x",
                "field": "elo",
                "row_count": 10,
                "non_null_count": 10,
                "fill_rate": 1.0,
                "status": "ok",
                "created_at": now,
            }
        ]
    )
    return cfg, data_dir


def test_regulaerer_build_bleibt_unberuehrt(build_env):
    """Kein Flag, keine Fixierung: das Manifest traegt keinen
    beispiel_fixierung-Schluessel, der Bestand bleibt unveraendert — auch
    mit vorhandener (kaputter!) Fixierungs-Config, die nie gelesen wird."""
    cfg, data_dir = build_env
    (cfg / "beispiel_fixierung.yaml").write_text("kaputt: [", encoding="utf-8")
    result = build_snapshot(data_dir)
    manifest = json.loads(
        (result.path / "manifest.json").read_text(encoding="utf-8")
    )
    assert "beispiel_fixierung" not in manifest
    con = duckdb.connect(str(result.path / "squadvector.duckdb"), read_only=True)
    try:
        # Unveraendert wie ohne Fixierung: das Fixture-Spiel 500 traegt
        # keinen Endstand und bleibt datenstand-first anstehend, Panels
        # (Events/Momentum) bleiben stehen.
        assert con.execute(
            "SELECT status FROM core.game WHERE game_id = 500"
        ).fetchone()[0] == "anstehend"
        assert con.execute(
            "SELECT count(*) FROM stats.game_event WHERE game_id = 500"
        ).fetchone()[0] > 0
    finally:
        con.close()


def test_build_beispiel_fixiert_und_weist_manifest_aus(build_env, capsys):
    """CLI-Strecke build --beispiel: Spiel 500 wird live (Zwischenstand aus
    dem Tor in Minute 23), die unbekannte anstehend-ID wird uebersprungen,
    das Manifest weist die Fixierung aus, das DQ-Gate bleibt gruen."""
    cfg, data_dir = build_env
    (cfg / "beispiel_fixierung.yaml").write_text(
        "live:\n"
        "  game_id: 500\n"
        "  minute:\n"
        "    period: 2\n"
        "    minute: 63\n"
        "anstehend:\n"
        "  - game_id: 999999\n",
        encoding="utf-8",
    )
    assert main(["build", "--beispiel"]) == 0
    out = capsys.readouterr().out
    assert "gebaut und aktiviert" in out

    snapshots = data_dir / "snapshots"
    version = json.loads(
        (snapshots / "active.json").read_text(encoding="utf-8")
    )["version"]
    manifest = json.loads(
        (snapshots / version / "manifest.json").read_text(encoding="utf-8")
    )
    fixierung = manifest["beispiel_fixierung"]
    # Datenstand-Doku: der hinweis benennt die gewollte Diskrepanz zwischen
    # realem Build-Stichtag und kuratiertem Fixierungstag.
    assert "kuratierte Demo-Ueberlagerung" in fixierung["hinweis"]
    assert fixierung["uebersprungen"] == [999999]
    assert fixierung["spiele"] == [
        {
            "game_id": 500,
            "ziel_status": "live",
            "minute": {"period": 2, "minute": 63, "added": None},
            "zwischenstand": {"heim": 1, "auswaerts": 0},
        }
    ]
    con = duckdb.connect(
        str(snapshots / version / "squadvector.duckdb"), read_only=True
    )
    try:
        assert con.execute(
            "SELECT status, home_goals, away_goals, minute_period, minute "
            "FROM core.game WHERE game_id = 500"
        ).fetchone() == ("live", 1, 0, 2, 63)
    finally:
        con.close()


def test_build_beispiel_mit_kaputter_config_bricht_vor_dem_build_ab(build_env):
    cfg, data_dir = build_env
    (cfg / "beispiel_fixierung.yaml").write_text(
        "live: {game_id: 500, minute: {period: 9, minute: 63}}\n"
        "anstehend:\n  - game_id: 2\n",
        encoding="utf-8",
    )
    with pytest.raises(SnapshotError, match="period muss 1 oder 2"):
        build_snapshot(data_dir, beispiel=True)
    # Abbruch VOR dem Build: kein Snapshot entstanden, nichts aktiviert.
    assert not (data_dir / "snapshots" / "active.json").exists()
