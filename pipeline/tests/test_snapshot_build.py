import json
from datetime import datetime, timezone

import duckdb
import pytest
from snapshot_fixtures import domain_yaml, seed_mapping_raw

from squadvector_core.schema import SNAPSHOT_SCHEMA_VERSION, read_pointer
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.jobs import PipelineLockError, pipeline_lock
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.snapshot import build as build_mod
from squadvector_pipeline.snapshot.activate import mark_example
from squadvector_pipeline.snapshot.build import build_snapshot

# P13: Netzfrei-Guard fuer alle Build-Tests — der Mapping-Ingest im
# Build darf hier nie ins Netz (Bestand kommt aus seed_mapping_raw).
pytestmark = pytest.mark.usefixtures("no_network")



@pytest.fixture(autouse=True)
def configs_dir(tmp_path, monkeypatch):
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "domain.yaml").write_text(domain_yaml(keep_last=3), encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))
    return cfg


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    # Mapping-Roh-Bestand (1.6): der cache-first-Ingest im Build laedt
    # dann nichts nach — Tests bleiben netzfrei.
    seed_mapping_raw(d)
    return d


def _cov(run_id, source, league, season, field, *, row_count, fill_rate, status="ok"):
    non_null = 0 if fill_rate is None else int(round(fill_rate * row_count))
    return {
        "run_id": run_id,
        "source": source,
        "league": league,
        "season": season,
        "reader": "read_x",
        "field": field,
        "row_count": row_count,
        "non_null_count": non_null,
        "fill_rate": fill_rate,
        "status": status,
        "created_at": datetime.now(timezone.utc),
    }


def _seed_inventory(data_dir):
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
            # voll: alle Felder >= 0.90
            _cov("r1", "clubelo", "GER-Bundesliga", 2024, "elo", row_count=100, fill_rate=1.0),
            _cov("r1", "clubelo", "GER-Bundesliga", 2024, "team", row_count=100, fill_rate=0.95),
            # teilweise: ein Feld unter der voll-Grenze, aber ueber teilweise
            _cov("r1", "clubelo", "ENG-Premier League", 2024, "elo", row_count=100, fill_rate=0.5),
            # fehlt: keine Daten
            _cov("r1", "clubelo", "ESP-La Liga", 2024, "elo", row_count=0, fill_rate=None),
            # fehlt: Zeilen vorhanden, aber Spalte fehlt (fill_rate NULL),
            # kein Feld erreicht die teilweise-Grenze
            _cov(
                "r1", "clubelo", "FRA-Ligue 1", 2024, "team",
                row_count=50, fill_rate=None, status="fehlt",
            ),
        ]
    )
    store.record_finding(
        run_id="r1", source="sofascore", probe="heatmap", befund="Heatmap verfuegbar."
    )
    return store


def test_build_creates_layout_manifest_and_activates(data_dir):
    _seed_inventory(data_dir)
    result = build_snapshot(data_dir)

    snap_dir = data_dir / "snapshots" / result.snapshot_id
    assert snap_dir.is_dir()
    assert (snap_dir / "squadvector.duckdb").is_file()
    assert (snap_dir / "models").is_dir()
    assert (snap_dir / "manifest.json").is_file()
    assert read_pointer(data_dir / "snapshots" / "active.json") == result.snapshot_id

    manifest = json.loads((snap_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == SNAPSHOT_SCHEMA_VERSION
    assert manifest["cutoff_utc"].endswith("+00:00")
    by_source = {s["source"]: s for s in manifest["sources"]}
    assert by_source["clubelo"]["cutoff_utc"] is not None
    assert by_source["clubelo"]["coverage_rows"] == 5
    # Quelle nur mit Befund (ohne Coverage) erscheint mit 0 Zeilen
    assert by_source["sofascore"]["coverage_rows"] == 0
    assert manifest["coverage"]["rows"] == 5
    assert manifest["parameters"]["coverage"]["voll"] == 0.90


def test_build_writes_namespaces_and_meta_tables(data_dir):
    _seed_inventory(data_dir)
    result = build_snapshot(data_dir)
    con = duckdb.connect(
        str(data_dir / "snapshots" / result.snapshot_id / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        schemas = {r[0] for r in con.execute("SELECT schema_name FROM duckdb_schemas()").fetchall()}
        assert {"core", "stats", "ml", "meta"} <= schemas
        levels = dict(
            con.execute("SELECT league, level FROM meta.coverage_levels").fetchall()
        )
        assert levels["GER-Bundesliga"] == "voll"
        assert levels["ENG-Premier League"] == "teilweise"
        assert levels["ESP-La Liga"] == "fehlt"
        assert levels["FRA-Ligue 1"] == "fehlt"
        params = dict(con.execute("SELECT key, value_json FROM meta.parameters").fetchall())
        assert json.loads(params["coverage.voll"]) == 0.90
        assert json.loads(params["coverage.teilweise"]) == 0.30
        assert con.execute("SELECT count(*) FROM meta.findings").fetchone()[0] == 1
    finally:
        con.close()


def test_build_increments_laufnr(data_dir):
    _seed_inventory(data_dir)
    first = build_snapshot(data_dir)
    second = build_snapshot(data_dir)
    assert first.snapshot_id.split("_")[0] == "0001"
    assert second.snapshot_id.split("_")[0] == "0002"
    assert read_pointer(data_dir / "snapshots" / "active.json") == second.snapshot_id


def test_aborted_build_leaves_active_untouched_and_no_half_snapshot(data_dir, monkeypatch):
    _seed_inventory(data_dir)
    first = build_snapshot(data_dir)

    def boom(*args, **kwargs):
        raise SnapshotError("Injizierter Testfehler")

    monkeypatch.setattr(build_mod, "_write_manifest", boom)
    with pytest.raises(SnapshotError, match="Injizierter Testfehler"):
        build_snapshot(data_dir)

    # Aktiver Snapshot unveraendert, kein halber Snapshot ausserhalb .staging/
    assert read_pointer(data_dir / "snapshots" / "active.json") == first.snapshot_id
    visible = {
        p.name
        for p in (data_dir / "snapshots").iterdir()
        if p.is_dir() and p.name != ".staging"
    }
    assert visible == {first.snapshot_id}
    # Staging-Rest bleibt liegen und wird vom naechsten Build-Start geraeumt
    staging = data_dir / "snapshots" / ".staging"
    assert any(staging.iterdir())
    monkeypatch.undo()
    build_snapshot(data_dir)
    remaining = [p.name for p in staging.iterdir()]
    assert remaining == []


def test_retention_keeps_last_n_and_protects_active_and_example(data_dir):
    _seed_inventory(data_dir)
    first = build_snapshot(data_dir)
    mark_example(data_dir, first.snapshot_id)
    versions = [first.snapshot_id]
    # Aufraeumen greift nur beim Build-Start: erst der sechste Build sieht
    # fuenf Bestandsversionen und loescht die aelteste ungeschuetzte (0002).
    for _ in range(5):
        versions.append(build_snapshot(data_dir).snapshot_id)

    existing = sorted(
        p.name
        for p in (data_dir / "snapshots").iterdir()
        if p.is_dir() and p.name != ".staging"
    )
    # keep_last=3 plus geschuetzte Beispiel-Version 0001; 0002 ist geloescht
    assert versions[1] not in existing
    assert first.snapshot_id in existing
    assert set(versions[-3:]) <= set(existing)


def test_coverage_levels_boundary_cases(data_dir):
    """P3: dreistufige Regel mit Grenzfaellen — genau auf der voll-Grenze,
    genau auf der teilweise-Grenze, alles unter der teilweise-Grenze."""
    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {"run_id": "r1", "source": "clubelo", "status": "ok", "started_at": now, "finished_at": now}
    )
    store.record_coverage(
        [
            # voll: alle Felder genau auf oder ueber der voll-Grenze (0.90)
            _cov("r1", "clubelo", "L-Voll", 2024, "a", row_count=10, fill_rate=0.90),
            _cov("r1", "clubelo", "L-Voll", 2024, "b", row_count=10, fill_rate=1.0),
            # teilweise: ein Feld genau auf der teilweise-Grenze (0.30)
            _cov("r1", "clubelo", "L-Teil", 2024, "a", row_count=10, fill_rate=0.30),
            # fehlt: alle Felder unter der teilweise-Grenze
            _cov("r1", "clubelo", "L-Fehlt", 2024, "a", row_count=10, fill_rate=0.29),
            _cov("r1", "clubelo", "L-Fehlt", 2024, "b", row_count=10, fill_rate=0.0),
        ]
    )
    result = build_snapshot(data_dir)
    con = duckdb.connect(
        str(data_dir / "snapshots" / result.snapshot_id / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        levels = dict(con.execute("SELECT league, level FROM meta.coverage_levels").fetchall())
    finally:
        con.close()
    assert levels == {"L-Voll": "voll", "L-Teil": "teilweise", "L-Fehlt": "fehlt"}


def test_source_cutoff_follows_contributing_run_not_newer_ok_run(data_dir):
    """P10: der Quellen-Stichtag ist der juengste Lauf, dessen Coverage in
    die uebernommene latest-Coverage eingeflossen ist — nicht ein juengerer
    ok-Lauf ohne Coverage-Zeilen."""
    store = ReportStore(data_dir)
    t1 = datetime(2026, 7, 10, 12, 0, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 7, 11, 12, 0, 0, tzinfo=timezone.utc)
    store.record_run(
        {"run_id": "r1", "source": "clubelo", "status": "ok", "started_at": t1, "finished_at": t1}
    )
    store.record_coverage(
        [_cov("r1", "clubelo", "GER-Bundesliga", 2024, "elo", row_count=10, fill_rate=1.0)]
    )
    # Juengerer ok-Lauf ohne Coverage-Zeilen (z. B. reiner Cache-Treffer)
    store.record_run(
        {"run_id": "r2", "source": "clubelo", "status": "ok", "started_at": t2, "finished_at": t2}
    )
    result = build_snapshot(data_dir)
    by_source = {s["source"]: s for s in result.manifest.sources}
    assert by_source["clubelo"]["cutoff_utc"] == t1.isoformat()


def test_retention_with_corrupt_pointer_deletes_nothing(data_dir):
    """P6: unlesbarer Pointer bricht die Aufbewahrung ab statt den
    Loeschschutz freizugeben."""
    _seed_inventory(data_dir)
    versions = [build_snapshot(data_dir).snapshot_id for _ in range(4)]
    (data_dir / "snapshots" / "example.json").write_text("{kaputt", encoding="utf-8")
    with pytest.raises(SnapshotError, match="Aufbewahrung abgebrochen"):
        build_snapshot(data_dir)  # keep_last=3, wuerde sonst 0001 loeschen
    existing = {
        p.name
        for p in (data_dir / "snapshots").iterdir()
        if p.is_dir() and p.name != ".staging"
    }
    assert set(versions) <= existing


def test_build_lock_refuses_concurrent_run_with_german_message(data_dir):
    """P6/1.7: vereinheitlichtes Pipeline-Lock (data/jobs/.lock) — ein
    zweiter Lauf verweigert definiert, mit Besitzer in der Meldung."""
    _seed_inventory(data_dir)
    with pipeline_lock(data_dir, owner="test-besitzer"):
        with pytest.raises(PipelineLockError, match="Ein anderer Pipeline-Lauf ist aktiv"):
            build_snapshot(data_dir)
        with pytest.raises(PipelineLockError, match="test-besitzer"):
            build_snapshot(data_dir)
    # Das Lock liegt unter data/jobs/, das alte snapshots/.build.lock gibt es nicht mehr
    assert (data_dir / "jobs" / ".snapshot.lock").is_file()
    assert not (data_dir / "snapshots" / ".build.lock").exists()
    # Nach Freigabe laeuft der Build normal durch
    assert build_snapshot(data_dir).snapshot_id.endswith(datetime.now(timezone.utc).strftime("%Y%m%d"))


def test_build_without_inventory_fails_with_german_message(data_dir):
    with pytest.raises(SnapshotError, match="Inventur"):
        build_snapshot(data_dir)


def test_build_rejects_broken_domain_config(data_dir, configs_dir):
    _seed_inventory(data_dir)
    (configs_dir / "domain.yaml").write_text(
        "coverage:\n  voll: 2.0\n  teilweise: 0.30\nsnapshot_keep_last: 3\n",
        encoding="utf-8",
    )
    with pytest.raises(SnapshotError, match="coverage.voll"):
        build_snapshot(data_dir)


def test_duplicate_yaml_keys_are_rejected_with_german_message(data_dir, configs_dir):
    """P9: doppelte Mapping-Keys wuerden sonst still 'letzter gewinnt' laden."""
    _seed_inventory(data_dir)
    (configs_dir / "domain.yaml").write_text(
        domain_yaml(keep_last=3) + "snapshot_keep_last: 9\n", encoding="utf-8"
    )
    with pytest.raises(SnapshotError, match="doppelter Schluessel 'snapshot_keep_last'"):
        build_snapshot(data_dir)


def test_non_json_serializable_dq_section_fails_with_german_message(data_dir, configs_dir):
    """P8: YAML-Datum in der dq-Sektion (JSON kennt keine Datumstypen) bricht
    mit deutscher Meldung ab statt mit TypeError-Traceback."""
    _seed_inventory(data_dir)
    # Section-Ebene traegt einen freien Key mit YAML-Datum: passiert die
    # Schwellen-Validierung, ist aber nicht JSON-serialisierbar.
    (configs_dir / "domain.yaml").write_text(
        domain_yaml(keep_last=3).replace(
            "  duplicates:\n", "  duplicates:\n    notiz: 2026-01-01\n"
        ),
        encoding="utf-8",
    )
    with pytest.raises(SnapshotError, match="Sektion nicht JSON-serialisierbar"):
        build_snapshot(data_dir)


def test_clean_staging_logs_removed_directories(data_dir, caplog):
    """P7: geraeumte Staging-Reste (auch DQ-blockierte Forensik-Snapshots)
    hinterlassen eine Logzeile mit Verzeichnisname."""
    staging = data_dir / "snapshots" / ".staging" / "0007_20260701"
    staging.mkdir(parents=True)
    with caplog.at_level("INFO", logger="squadvector.snapshot"):
        build_mod._clean_staging(data_dir)
    assert not staging.exists()
    assert any(
        "0007_20260701" in record.getMessage() and "geraeumt" in record.getMessage()
        for record in caplog.records
    )


# --- Beobachtbarkeit (Story 10.1) ----------------------------------------


def _seed_sofascore_cache(data_dir, *, mit_statistik=True):
    """Sofascore-Rohbestand: eine Runde mit zwei Events, eines mit Statistik.

    Der Build laeuft mit Budget 0 (Fixture) — die Coverage-Meldung liest also
    ausschliesslich diesen Cache, nicht das Netz.
    """
    raw = data_dir / "raw" / "sofascore"
    raw.mkdir(parents=True, exist_ok=True)
    (raw / "seasons_35.json").write_text(
        json.dumps({"seasons": [{"year": "24/25", "id": 77333}]}), encoding="utf-8"
    )
    (raw / "events_35_77333_r1.json").write_text(
        json.dumps({"events": [{"id": 111}, {"id": 222}]}), encoding="utf-8"
    )
    if mit_statistik:
        (raw / "statistics_111.json").write_text(
            json.dumps({"statistics": [{"period": "ALL"}]}), encoding="utf-8"
        )
    (raw / "graph_111.json").write_text(
        json.dumps({"graphPoints": [{"minute": 1, "value": 5}]}), encoding="utf-8"
    )
    return raw


def test_manifest_traegt_request_bilanz_und_zuordnung(data_dir):
    """AR-18: das Manifest fuehrt die Request-Bilanz je Phase und Endpunkt
    unter 'requests', die Zuordnungs-Statistik liegt eine Ebene DANEBEN."""
    _seed_inventory(data_dir)
    result = build_snapshot(data_dir)
    manifest = json.loads(
        (data_dir / "snapshots" / result.snapshot_id / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert set(manifest["requests"]) == {
        "match-stats",
        "events",
        "spieler-statistik",
        "shotmap",
    }
    phase = manifest["requests"]["match-stats"]
    assert phase["quelle"] == "sofascore"
    assert phase["requests"] == 0
    assert phase["sperre"] is None
    assert isinstance(phase["endpunkte"], dict)
    # Spieler-Match-Statistik-Phase (Story 10.2): eigene Bilanz je Endpunkt.
    assert manifest["requests"]["spieler-statistik"]["quelle"] == "sofascore"
    # Die Zuordnung gehoert keiner einzelnen Phase: sie steht daneben.
    assert "zuordnung" not in manifest["requests"]
    assert manifest["zuordnung"]["quelle"] == "sofascore"
    assert manifest["zuordnung"]["fuzzy_vergleiche"] == 0
    assert manifest["zuordnung"]["kollisionen"] == 0
    # Kalibrier-Güte-Lauf hinterlaesst eine Manifest-Spur (M4), auch wenn kein
    # Spiel Graph UND Schuesse traegt (Spielzahl 0).
    assert "spiele" in manifest["momentum_kalibrierung"]


def test_momentum_quellseitig_leer_schliesst_nur_wirklich_leere_aus():
    """M3: der Completeness-Nenner-Ausschluss fuer game_momentum stellt auf
    'keine Reihe erzeugt UND quellseitig leer' ab, nicht auf die reine
    Marker-Schnittmenge.

    - g1: Graph leer + Shotmap leer, keine Reihe -> ausgeschlossen (beide leer).
    - g2: Graph leer + Shotmap-Inhalt, aber keine nutzbaren Schuesse (keine
      Reihe) -> ausgeschlossen (der frueher uebersehene Leak).
    - g3: Graph leer + Fallback-Reihe erzeugt -> NICHT ausgeschlossen (im Zaehler).
    - g4: Graph leer, Shotmap ungeholt (Budget) -> NICHT ausgeschlossen (bleibt
      im Nenner, ein kuenftiger Build fuellt es).
    """
    leer = build_mod._momentum_quellseitig_leer(
        graph_leer={1, 2, 3, 4},
        shotmap_leer={1},
        mit_momentum_reihe={3},
        mit_schuessen={2, 3},
    )
    assert leer == {1, 2}


def test_meta_parameters_traegt_backfill_budget_und_fenster(data_dir):
    """AR-13: Budget, Drossel, Sperr-Codes, Fenster und die Strip-Felder
    fliessen als meta.parameters aus dem Snapshot."""
    _seed_inventory(data_dir)
    result = build_snapshot(data_dir)
    con = duckdb.connect(
        str(data_dir / "snapshots" / result.snapshot_id / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        params = dict(
            con.execute("SELECT key, value_json FROM meta.parameters").fetchall()
        )
    finally:
        con.close()
    sofascore = json.loads(params["sofascore"])
    assert sofascore["backfill"]["request_budget"] == 50
    assert sofascore["backfill"]["abort_on_status"] == [403, 429]
    assert sofascore["backfill"]["fenster"] == []
    assert json.loads(params["cache"])["strip_fields"] == {
        "lineups": ["missingPlayers"]
    }
    # Das Manifest traegt dieselben Werte.
    manifest = json.loads(
        (data_dir / "snapshots" / result.snapshot_id / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest["parameters"]["sofascore"] == sofascore


_INVENTORY_YAML = """\
seasons:
  default: [2021, 2022, 2023, 2024, 2025]
sources:
  transfermarkt:
    competition_ids:
      ENG-Premier League: GB1
      ESP-La Liga: ES1
      GER-Bundesliga: L1
      ITA-Serie A: IT1
      FRA-Ligue 1: FR1
"""


def test_sofascore_und_tm_coverage_im_erzeugenden_build(data_dir, configs_dir):
    """Die Coverage-Meldung laeuft VOR _write_snapshot_db: der ERZEUGENDE
    Snapshot traegt echte coverage_rows fuer sofascore UND transfermarkt (H3),
    das Liga-Vokabular ist GER-Bundesliga (H4, nicht L1), und der Stichtag
    zeigt auf den Datenstand des Rohbestands, NIE auf die Bauzeit (H2)."""
    (configs_dir / "inventory.yaml").write_text(_INVENTORY_YAML, encoding="utf-8")
    _seed_inventory(data_dir)
    raw = _seed_sofascore_cache(data_dir)
    result = build_snapshot(data_dir)

    manifest = json.loads(
        (data_dir / "snapshots" / result.snapshot_id / "manifest.json").read_text(
            encoding="utf-8"
        )
    )
    by_source = {s["source"]: s for s in manifest["sources"]}
    assert by_source["sofascore"]["coverage_rows"] == 3  # drei Endpunkte, eine Liga
    # H3: transfermarkt traegt echte coverage_rows statt 0 (game 500, L1 2024).
    assert by_source["transfermarkt"]["coverage_rows"] > 0
    # Stichtag = juengste Cache-Mtime, nicht die Bauzeit (H2).
    stand = max(p.stat().st_mtime for p in raw.glob("*.json"))
    cutoff = datetime.fromtimestamp(stand, tz=timezone.utc)
    gemeldet = datetime.fromisoformat(by_source["sofascore"]["cutoff_utc"])
    assert abs((gemeldet - cutoff).total_seconds()) < 1
    assert gemeldet < datetime.fromisoformat(manifest["cutoff_utc"])
    assert datetime.fromisoformat(
        by_source["transfermarkt"]["cutoff_utc"]
    ) < datetime.fromisoformat(manifest["cutoff_utc"])

    con = duckdb.connect(
        str(data_dir / "snapshots" / result.snapshot_id / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        rows = con.execute(
            "SELECT reader, league, season, row_count, non_null_count, fill_rate "
            "FROM meta.coverage WHERE source = 'sofascore' ORDER BY reader"
        ).fetchall()
        tm_reader = {
            r[0]
            for r in con.execute(
                "SELECT DISTINCT reader FROM meta.coverage WHERE source = 'transfermarkt'"
            ).fetchall()
        }
        tm_league = {
            r[0]
            for r in con.execute(
                "SELECT DISTINCT league FROM meta.coverage WHERE source = 'transfermarkt'"
            ).fetchall()
        }
        # Kein Liga-Vokabular doppelt: (source, league, season) je einmal.
        doppelt = con.execute(
            "SELECT count(*) FROM (SELECT source, league, season "
            "FROM meta.coverage_levels GROUP BY 1,2,3 HAVING count(*) > 1)"
        ).fetchone()[0]
    finally:
        con.close()
    # H4: das Liga-Vokabular ist GER-Bundesliga, nicht L1.
    assert {r[1] for r in rows} == {"GER-Bundesliga"}
    assert {r[2] for r in rows} == {2024}
    bilanz = {r[0]: (r[3], r[4], r[5]) for r in rows}
    assert bilanz["event_statistics"] == (2, 1, 0.5)
    assert bilanz["event_graph"] == (2, 1, 0.5)
    assert bilanz["event_incidents"] == (2, 0, 0.0)
    # H3/H4: eigener Reader-Namensraum (r2_*), gleiches Liga-Vokabular.
    assert tm_reader == {"r2_game_events", "r2_game_lineups"}
    assert tm_league == {"GER-Bundesliga"}
    assert doppelt == 0


def test_entferne_kollidierte_stats_raeumt_sofascore_zeilen(tmp_path):
    """H1: nach beiden Phasen fallen die Sofascore-Zeilen kollidierter Spiele
    weg — auch die match_stats-Zeilen aus der frueheren Phase. Die TM-Timeline
    (game_event mit quelle transfermarkt) und die eigene Momentum-Reihe bleiben.
    """
    from squadvector_pipeline.snapshot.build import _entferne_kollidierte_stats
    from squadvector_pipeline.snapshot.zuordnung import EventResolver

    db = tmp_path / "staging.duckdb"
    con = duckdb.connect(str(db))
    con.execute('CREATE SCHEMA IF NOT EXISTS "stats"')
    con.execute("CREATE TABLE stats.match_stats (game_id BIGINT, quelle VARCHAR)")
    con.executemany(
        "INSERT INTO stats.match_stats VALUES (?, 'sofascore')", [[500], [600]]
    )
    # Volle Team-Kategorien (Story 10.4): auch sie fallen fuer kollidierte
    # Spiele weg, sonst bliebe die Statistik eines fremden Events sichtbar.
    con.execute(
        "CREATE TABLE stats.match_stats_kategorie (game_id BIGINT, quelle VARCHAR)"
    )
    con.executemany(
        "INSERT INTO stats.match_stats_kategorie VALUES (?, 'sofascore')",
        [[500], [500], [600]],
    )
    con.execute("CREATE TABLE stats.game_event (game_id BIGINT, quelle VARCHAR)")
    con.executemany(
        "INSERT INTO stats.game_event VALUES (?, ?)",
        [[500, "sofascore"], [500, "transfermarkt"], [600, "sofascore"]],
    )
    con.execute("CREATE TABLE stats.game_momentum (game_id BIGINT, quelle VARCHAR)")
    con.executemany(
        "INSERT INTO stats.game_momentum VALUES (?, ?)",
        [[500, "sofascore"], [500, "eigene-berechnung"], [600, "sofascore"]],
    )
    con.close()

    resolver = EventResolver(tmp_path / "data")
    resolver.kollidierte_spiele = {500}
    entfernt = _entferne_kollidierte_stats(db, resolver)
    # match_stats 1 + match_stats_kategorie 2 + game_event sofascore 1 +
    # momentum sofascore 1.
    assert entfernt == 5

    con = duckdb.connect(str(db), read_only=True)
    try:
        assert con.execute(
            "SELECT game_id FROM stats.match_stats ORDER BY game_id"
        ).fetchall() == [(600,)]
        # Die Kategorie-Zeilen von 500 fallen weg, 600 bleibt.
        assert con.execute(
            "SELECT game_id FROM stats.match_stats_kategorie ORDER BY game_id"
        ).fetchall() == [(600,)]
        # Die TM-Zeile von 500 bleibt, nur die Sofascore-Zeile faellt weg.
        assert con.execute(
            "SELECT quelle FROM stats.game_event WHERE game_id = 500"
        ).fetchall() == [("transfermarkt",)]
        assert con.execute(
            "SELECT quelle FROM stats.game_momentum WHERE game_id = 500"
        ).fetchall() == [("eigene-berechnung",)]
    finally:
        con.close()


def test_sofascore_zuordnung_haengt_an_source_map_game(data_dir):
    """Anhang-Vertrag: die persistierte Zuordnung wird an core.source_map_game
    angehaengt (INSERT ohne CREATE) — die espn-Zeilen der Mapping-Phase bleiben
    stehen, der Fuzzy-Score wird durchgereicht (nie NULL), und der kritische
    DQ-Duplikat-Check auf (source, source_entity_id) haelt."""
    _seed_inventory(data_dir)
    _seed_sofascore_cache(data_dir)
    # Persistierte Zuordnung im Rohbestand: Spiel 500 (im Register) auf Event
    # 111, Spiel 9999 (nicht im Register) auf Event 222 — die zweite Zeile
    # muss beim Projizieren wegfallen.
    (data_dir / "raw" / "sofascore" / "event_map.json").write_text(
        json.dumps(
            {
                "format": 1,
                "quelle": "sofascore",
                "zuordnungen": {
                    "500": {"event_id": 111, "score": 0.97, "method": "fuzzy"},
                    "9999": {"event_id": 222, "score": 1.0, "method": "fuzzy"},
                },
            }
        ),
        encoding="utf-8",
    )
    result = build_snapshot(data_dir)
    con = duckdb.connect(
        str(data_dir / "snapshots" / result.snapshot_id / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        quellen = dict(
            con.execute(
                "SELECT source, count(*) FROM core.source_map_game GROUP BY source"
            ).fetchall()
        )
        sofascore_rows = con.execute(
            "SELECT source_entity_id, canonical_id, status, method, score "
            "FROM core.source_map_game WHERE source = 'sofascore'"
        ).fetchall()
        doppelt = con.execute(
            "SELECT count(*) FROM (SELECT source, source_entity_id "
            "FROM core.source_map_game GROUP BY 1, 2 HAVING count(*) > 1)"
        ).fetchone()[0]
    finally:
        con.close()
    assert quellen.get("espn")  # Mapping-Phase unberuehrt
    # Nur das Spiel, das core.game kennt: die tote Referenz auf 9999 faellt weg.
    assert sofascore_rows == [("111", 500, "auto", "fuzzy", 0.97)]
    assert doppelt == 0
    # Das DQ-Gate ist gruen geblieben (Duplikat-Check auf source_map_game).
    assert result.manifest.dq["gate"] == "bestanden"
