"""Tests fuer den Refresh (FR-47): Registry-Vertrag mit Dummy-Quellen,
Fehler-Isolation mit source_failed-Kennzeichnung, kooperativer Abbruch an
Phasengrenzen, Point of no Return, transfermarkt-register-Stand-Vergleich
und jobs-cleanup. Alles netzfrei (Dummy-Quellen, Fake-urlopen)."""

import gzip
import io
import json
import logging
import os
import time
import urllib.request
from datetime import datetime, timezone

import duckdb
import pytest
from snapshot_fixtures import domain_yaml, seed_mapping_raw

from squadvector_core import jobs as core_jobs
from squadvector_core.jobs import JobsConfig
from squadvector_pipeline.inventory.report import ReportStore
from squadvector_pipeline.jobs import pipeline_lock
from squadvector_pipeline.refresh import cleanup_jobs, run_refresh
from squadvector_pipeline.refresh.sources import (
    EspnRefreshSource,
    RefreshContext,
    RefreshOutcome,
    RefreshSource,
    TransfermarktRegisterRefreshSource,
)
from squadvector_pipeline.snapshot.build import build_snapshot

pytestmark = pytest.mark.usefixtures("no_network")

JOBS_CONFIG = JobsConfig(heartbeat_seconds=60.0, orphan_after_seconds=30.0, keep_last=10)


@pytest.fixture(autouse=True)
def configs_dir(tmp_path, monkeypatch):
    cfg = tmp_path / "configs"
    cfg.mkdir()
    (cfg / "domain.yaml").write_text(domain_yaml(keep_last=3), encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))
    return cfg


@pytest.fixture(autouse=True)
def clean_root_logger():
    """attach_log_file haengt FileHandler an den Root-Logger: nach jedem
    Test wieder abhaengen, sonst leaken Handles in Folgetests."""
    yield
    root = logging.getLogger()
    for handler in list(root.handlers):
        if isinstance(handler, logging.FileHandler):
            root.removeHandler(handler)
            handler.close()


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    seed_mapping_raw(d)
    _seed_inventory(d)
    return d


def _cov(source, league, season, field, *, row_count=10, fill_rate=1.0):
    return {
        "run_id": "r1",
        "source": source,
        "league": league,
        "season": season,
        "reader": "read_x",
        "field": field,
        "row_count": row_count,
        "non_null_count": int(round((fill_rate or 0) * row_count)),
        "fill_rate": fill_rate,
        "status": "ok",
        "created_at": datetime.now(timezone.utc),
    }


def _seed_inventory(data_dir):
    store = ReportStore(data_dir)
    now = datetime.now(timezone.utc)
    store.record_run(
        {"run_id": "r1", "source": "espn", "status": "ok", "started_at": now, "finished_at": now}
    )
    store.record_coverage(
        [
            _cov("espn", "GER-Bundesliga", 2024, "game"),
            _cov("kaputt", "GER-Bundesliga", 2024, "wert"),
        ]
    )
    return store


class DummyQuelle(RefreshSource):
    """Dummy ueber den Registry-Vertrag: Name plus refresh(ctx)."""

    def __init__(self, name="dummy", status="ok", message="Dummy gelaufen.", hook=None):
        self.name = name
        self._status = status
        self._message = message
        self._hook = hook
        self.calls = 0
        self.seen_data_dir = None

    def refresh(self, ctx: RefreshContext) -> RefreshOutcome:
        self.calls += 1
        self.seen_data_dir = ctx.data_dir
        if self._hook is not None:
            self._hook(ctx)
        if self._status == "raise":
            raise RuntimeError("Dummy explodiert")
        return RefreshOutcome(
            status=self._status, message=self._message, requests=2, duration_s=0.1
        )


def read_job(data_dir, job_id):
    return core_jobs.read_status(core_jobs.job_dir(data_dir, job_id))


JOB_ID = "20260712T120000Z_abc123"


def test_dummy_source_runs_via_registry_contract_and_activates(data_dir):
    """Dummy-Quelle laeuft ueber den Vertrag, ohne Job-Framework-Aenderung:
    injizierte Registry, runner.py bleibt unangetastet."""
    dummy = DummyQuelle()
    exit_code = run_refresh(
        data_dir, JOBS_CONFIG, job_id=JOB_ID, registry={"dummy": dummy}
    )
    assert exit_code == 0
    assert dummy.calls == 1
    assert dummy.seen_data_dir == data_dir
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_SUCCEEDED
    assert status.phase == "abgeschlossen"
    assert [s.name for s in status.sources] == ["dummy"]
    assert status.sources[0].status == core_jobs.SOURCE_OK
    assert status.sources[0].message == "Dummy gelaufen."
    # Nach den Quellen: Build durchs DQ-Gate plus Aktivierung
    active = json.loads((data_dir / "snapshots" / "active.json").read_text())
    assert active["version"]
    assert (core_jobs.job_dir(data_dir, JOB_ID) / core_jobs.LOG_FILENAME).is_file()


def test_failed_source_is_isolated_and_marked_source_failed(data_dir):
    """Eine ausgefallene Quelle stoppt den Lauf nicht; die Coverage traegt
    source_failed fuer diese Quelle (UX-DR3)."""
    registry = {
        "kaputt": DummyQuelle(name="kaputt", status="raise"),
        "dummy": DummyQuelle(),
    }
    exit_code = run_refresh(data_dir, JOBS_CONFIG, job_id=JOB_ID, registry=registry)
    assert exit_code == 0  # kein Gesamtabbruch
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_SUCCEEDED
    by_name = {s.name: s for s in status.sources}
    assert by_name["kaputt"].status == core_jobs.SOURCE_FAILED
    assert "Dummy explodiert" in by_name["kaputt"].message
    assert by_name["dummy"].status == core_jobs.SOURCE_OK
    assert "kaputt" in (status.message or "")

    active = json.loads((data_dir / "snapshots" / "active.json").read_text())
    con = duckdb.connect(
        str(data_dir / "snapshots" / active["version"] / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        flags = dict(
            con.execute(
                "SELECT source, bool_or(source_failed) FROM meta.coverage_levels GROUP BY source"
            ).fetchall()
        )
    finally:
        con.close()
    assert flags["kaputt"] is True
    assert flags["espn"] is False


def test_cancel_during_source_phase_ends_cancelled_before_build(data_dir):
    """Cancel-Marke waehrend der Quell-Phase: Endzustand cancelled an der
    Phasengrenze, kein Snapshot, active.json unveraendert."""

    def write_cancel(ctx):
        (core_jobs.job_dir(ctx.data_dir, JOB_ID) / core_jobs.CANCEL_FILENAME).touch()

    registry = {
        "a-erst": DummyQuelle(name="a-erst", hook=write_cancel),
        "b-danach": DummyQuelle(name="b-danach"),
    }
    exit_code = run_refresh(data_dir, JOBS_CONFIG, job_id=JOB_ID, registry=registry)
    assert exit_code == 1
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_CANCELLED
    by_name = {s.name: s for s in status.sources}
    assert by_name["a-erst"].status == core_jobs.SOURCE_OK
    assert by_name["b-danach"].status == core_jobs.SOURCE_PENDING  # nie gestartet
    assert not (data_dir / "snapshots" / "active.json").exists()
    assert "Quell-Bestand bleibt erhalten" in (status.message or "")


def test_cancel_before_first_source_cancels_everything(data_dir):
    job_directory = core_jobs.job_dir(data_dir, JOB_ID)
    job_directory.mkdir(parents=True)
    (job_directory / core_jobs.CANCEL_FILENAME).touch()
    dummy = DummyQuelle()
    exit_code = run_refresh(data_dir, JOBS_CONFIG, job_id=JOB_ID, registry={"dummy": dummy})
    assert exit_code == 1
    assert dummy.calls == 0
    assert read_job(data_dir, JOB_ID).state == core_jobs.STATE_CANCELLED


def test_all_sources_failed_ends_job_failed_without_build(data_dir):
    """Schlagen ALLE Quellen fehl, gibt es keinen Build: der Job endet
    failed mit deutscher Meldung, active.json bleibt unangetastet."""
    exit_code = run_refresh(
        data_dir,
        JOBS_CONFIG,
        job_id=JOB_ID,
        registry={"kaputt": DummyQuelle(name="kaputt", status="raise")},
    )
    assert exit_code == 1
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_FAILED
    assert "Alle Quellen fehlgeschlagen" in (status.message or "")
    assert not (data_dir / "snapshots" / "active.json").exists()


def test_refresh_sources_declare_coverage_names():
    """Der Refresh-Name muss nicht der Coverage-Name sein (FR-47):
    transfermarkt-register erscheint in der Coverage als 'transfermarkt'."""
    assert EspnRefreshSource.coverage_sources == ["espn"]
    assert TransfermarktRegisterRefreshSource.coverage_sources == ["transfermarkt"]


def test_failed_register_source_flags_mapped_coverage_name(data_dir):
    """Faellt die Register-Quelle aus, traegt die Coverage das Flag unter
    dem gemappten Namen 'transfermarkt' — notfalls per Fallback-Zeile,
    damit das Flag nie verschwindet."""
    tm = DummyQuelle(name="transfermarkt-register", status="raise")
    tm.coverage_sources = ["transfermarkt"]
    registry = {"transfermarkt-register": tm, "dummy": DummyQuelle()}
    exit_code = run_refresh(data_dir, JOBS_CONFIG, job_id=JOB_ID, registry=registry)
    assert exit_code == 0
    active = json.loads((data_dir / "snapshots" / "active.json").read_text())
    con = duckdb.connect(
        str(data_dir / "snapshots" / active["version"] / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        rows = con.execute(
            "SELECT level, source_failed FROM meta.coverage_levels "
            "WHERE source = 'transfermarkt'"
        ).fetchall()
    finally:
        con.close()
    assert rows, "Fallback-Zeile fuer transfermarkt fehlt"
    assert all(flag is True for _, flag in rows)
    assert rows[0][0] == "fehlt"  # keine Coverage-Zeilen: Fallback-Stufe


def test_budget_stopp_is_own_status_without_source_failed(data_dir):
    """Ein Budget-Stopp ist kein Fehler: eigener Quell-Status, kein
    source_failed-Flag, der Lauf endet erfolgreich."""
    registry = {
        "dummy": DummyQuelle(status="budget_stopp", message="Request-Budget erreicht.")
    }
    exit_code = run_refresh(data_dir, JOBS_CONFIG, job_id=JOB_ID, registry=registry)
    assert exit_code == 0
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_SUCCEEDED
    assert status.sources[0].status == core_jobs.SOURCE_BUDGET_STOP
    assert "Fehlgeschlagene Quelle(n)" not in (status.message or "")
    active = json.loads((data_dir / "snapshots" / "active.json").read_text())
    con = duckdb.connect(
        str(data_dir / "snapshots" / active["version"] / "squadvector.duckdb"),
        read_only=True,
    )
    try:
        flagged = con.execute(
            "SELECT count(*) FROM meta.coverage_levels WHERE source_failed"
        ).fetchone()[0]
    finally:
        con.close()
    assert flagged == 0


def test_unexpected_exception_ends_job_failed_not_frozen(data_dir, monkeypatch):
    """Job-Kontrakt (AD-6): auch eine unerwartete Exception (hier KeyError
    tief im Build) hinterlaesst nie ein eingefrorenes running."""
    import squadvector_pipeline.snapshot.build as build_mod

    def boom(*args, **kwargs):
        raise KeyError("boom")

    monkeypatch.setattr(build_mod, "build_snapshot", boom)
    exit_code = run_refresh(
        data_dir, JOBS_CONFIG, job_id=JOB_ID, registry={"dummy": DummyQuelle()}
    )
    assert exit_code == 1
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_FAILED
    assert "KeyError" in (status.message or "")


def test_build_phase_contract_dq_gate_is_point_of_no_return(data_dir):
    """Der Build ruft den Phasen-Hook in fester Reihenfolge; nach dem
    DQ-Entscheid kommt nur noch cancellable=False (Point of no Return)."""
    calls = []
    build_snapshot(data_dir, phase_callback=lambda p, c: calls.append((p, c)))
    # Wetter laeuft seit der Datenparitaet 2026-07-13 NACH den Sofascore-
    # Phasen: Match-Stats/Events tragen kickoff_utc nach, das Wetter-
    # Targeting braucht die Anstosszeit.
    assert calls == [
        ("ingest", True),
        ("mapping", True),
        ("match-stats", True),
        ("events", True),
        ("wetter", True),
        ("lineups", True),
        # Spieler-Match-Statistik und Feature-Views (Story 10.2) nach den
        # Lineups (Trikotnummern-Join), vor dem DQ-Gate.
        ("spieler-statistik", True),
        ("feature-views", True),
        # Schussdaten und Momentum-Kalibrierung (Story 10.3): nach den
        # Feature-Views, vor dem DQ-Gate.
        ("shotmap", True),
        ("momentum-kalibrierung", True),
        ("dq-gate", True),
        ("aktivierung", False),
    ]


def test_lock_busy_ends_job_failed_with_german_message(data_dir):
    with pipeline_lock(data_dir, owner="job:anderer"):
        exit_code = run_refresh(
            data_dir, JOBS_CONFIG, job_id=JOB_ID, registry={"dummy": DummyQuelle()}
        )
    assert exit_code == 1
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_FAILED
    assert "Pipeline-Lauf ist aktiv" in (status.message or "")
    assert "job:anderer" in (status.message or "")


def test_unknown_source_filter_fails_job_with_message(data_dir):
    exit_code = run_refresh(
        data_dir,
        JOBS_CONFIG,
        job_id=JOB_ID,
        source_filter="gibtsnicht",
        registry={"dummy": DummyQuelle()},
    )
    assert exit_code == 2
    status = read_job(data_dir, JOB_ID)
    assert status.state == core_jobs.STATE_FAILED
    assert "Unbekannte Refresh-Quelle 'gibtsnicht'" in (status.message or "")


def test_source_filter_runs_only_that_source(data_dir):
    """Einzel-Retry (AD-6): --source laeuft genau eine Quelle, danach Build."""
    a = DummyQuelle(name="a")
    b = DummyQuelle(name="b")
    exit_code = run_refresh(
        data_dir, JOBS_CONFIG, job_id=JOB_ID, source_filter="b", registry={"a": a, "b": b}
    )
    assert exit_code == 0
    assert a.calls == 0
    assert b.calls == 1
    status = read_job(data_dir, JOB_ID)
    assert [s.name for s in status.sources] == ["b"]


def test_invalid_job_id_is_rejected(data_dir, capsys):
    exit_code = run_refresh(
        data_dir, JOBS_CONFIG, job_id="../boese", registry={"dummy": DummyQuelle()}
    )
    assert exit_code == 2
    assert "Ungueltige Job-ID" in capsys.readouterr().err


def test_espn_refresh_without_bestand_is_ok_noop(tmp_path):
    """Ohne inventarisierten espn-Bestand: definierter Leerlauf, 0 Requests
    (kein Erst-Scrape ueber den Refresh)."""
    data = tmp_path / "leer"
    data.mkdir()
    outcome = EspnRefreshSource().refresh(RefreshContext(data_dir=data))
    assert outcome.status == core_jobs.SOURCE_OK
    assert outcome.requests == 0
    assert "Kein espn-Bestand" in outcome.message


class _FakeResponse:
    def __init__(self, headers: dict, payload: bytes = b""):
        self._headers = headers
        self._payload = payload

    def read(self):
        return self._payload

    @property
    def headers(self):
        class _H(dict):
            def get(self, key, default=None):
                return dict.get(self, key, default)

        return _H(self._headers)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _fake_urlopen(remote_stands: dict, calls: list):
    payload = gzip.compress(b"col\n1\n")

    def opener(request, timeout=None):
        name = request.full_url.rsplit("/", 1)[-1]
        calls.append((request.get_method(), name))
        headers = {}
        if remote_stands.get(name):
            headers["Last-Modified"] = remote_stands[name]
        if request.get_method() == "HEAD":
            return _FakeResponse(headers)
        return _FakeResponse(headers, payload)

    return opener


def _seed_tm_mirror(data_dir, stand="Mon, 01 Jun 2026 00:00:00 GMT"):
    base = data_dir / "raw" / "transfermarkt"
    base.mkdir(parents=True, exist_ok=True)
    # Seit Story 2.1 gehoert competitions.csv.gz zum TM-Register (TM_FILES).
    for name in ("players", "clubs", "games", "competitions"):
        target = base / f"{name}.csv.gz"
        target.write_bytes(gzip.compress(b"alt\n0\n"))
        (base / f"{name}.csv.gz.meta.json").write_text(
            json.dumps({"url": "x", "last_modified": stand, "geladen": "t", "groesse_bytes": 1}),
            encoding="utf-8",
        )


def test_tm_register_unchanged_needs_only_head_requests(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    _seed_tm_mirror(data)
    before = {
        p.name: p.read_bytes() for p in (data / "raw" / "transfermarkt").glob("*.csv.gz")
    }
    stand = "Mon, 01 Jun 2026 00:00:00 GMT"
    calls: list = []
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        _fake_urlopen(
            {f"{n}.csv.gz": stand for n in ("players", "clubs", "games", "competitions")},
            calls,
        ),
    )
    outcome = TransfermarktRegisterRefreshSource().refresh(RefreshContext(data_dir=data))
    assert outcome.status == core_jobs.SOURCE_OK
    assert [m for m, _ in calls] == ["HEAD", "HEAD", "HEAD", "HEAD"]
    assert outcome.requests == 4
    after = {
        p.name: p.read_bytes() for p in (data / "raw" / "transfermarkt").glob("*.csv.gz")
    }
    assert after == before  # byte-identisch, nichts neu geladen
    assert "unveraendert" in outcome.message


def test_tm_register_reloads_only_newer_file(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    _seed_tm_mirror(data)
    alt = "Mon, 01 Jun 2026 00:00:00 GMT"
    neu = "Fri, 10 Jul 2026 00:00:00 GMT"
    calls: list = []
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        _fake_urlopen(
            {
                "players.csv.gz": neu,
                "clubs.csv.gz": alt,
                "games.csv.gz": alt,
                "competitions.csv.gz": alt,
            },
            calls,
        ),
    )
    outcome = TransfermarktRegisterRefreshSource().refresh(RefreshContext(data_dir=data))
    assert outcome.status == core_jobs.SOURCE_OK
    assert calls.count(("GET", "players.csv.gz")) == 1
    assert not [c for c in calls if c[0] == "GET" and c[1] != "players.csv.gz"]
    assert outcome.requests == 5  # 4 HEAD + 1 GET
    meta = json.loads(
        (data / "raw" / "transfermarkt" / "players.csv.gz.meta.json").read_text()
    )
    assert meta["last_modified"] == neu
    assert "players.csv.gz neu geladen" in outcome.message


def test_tm_register_downloads_missing_file_directly(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    _seed_tm_mirror(data)
    (data / "raw" / "transfermarkt" / "games.csv.gz").unlink()
    stand = "Mon, 01 Jun 2026 00:00:00 GMT"
    calls: list = []
    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        _fake_urlopen({f"{n}.csv.gz": stand for n in ("players", "clubs", "games")}, calls),
    )
    outcome = TransfermarktRegisterRefreshSource().refresh(RefreshContext(data_dir=data))
    assert ("GET", "games.csv.gz") in calls
    assert "games.csv.gz fehlte lokal" in outcome.message
    assert (data / "raw" / "transfermarkt" / "games.csv.gz").is_file()


def test_tm_register_isolates_error_per_file(tmp_path, monkeypatch):
    """Fehler-Isolation je Datei: ein Timeout bei players bricht clubs und
    games nicht ab — Status fehler, aber mit Teil-Protokoll der anderen."""
    data = tmp_path / "data"
    data.mkdir()
    _seed_tm_mirror(data)
    stand = "Mon, 01 Jun 2026 00:00:00 GMT"
    calls: list = []
    inner = _fake_urlopen(
        {f"{n}.csv.gz": stand for n in ("players", "clubs", "games")}, calls
    )

    def opener(request, timeout=None):
        name = request.full_url.rsplit("/", 1)[-1]
        if name == "players.csv.gz":
            calls.append((request.get_method(), name))
            raise TimeoutError("Zeitueberschreitung beim HEAD")
        return inner(request, timeout)

    monkeypatch.setattr(urllib.request, "urlopen", opener)
    outcome = TransfermarktRegisterRefreshSource().refresh(RefreshContext(data_dir=data))
    assert outcome.status == core_jobs.SOURCE_FAILED
    assert "players.csv.gz fehlgeschlagen: TimeoutError" in outcome.message
    assert "clubs.csv.gz unveraendert" in outcome.message
    assert "games.csv.gz unveraendert" in outcome.message
    assert ("HEAD", "clubs.csv.gz") in calls and ("HEAD", "games.csv.gz") in calls


def _fake_job(data_dir, job_id, state, *, heartbeat_age_s=0.0, pid=None):
    heartbeat = datetime.now(timezone.utc).timestamp() - heartbeat_age_s
    status = core_jobs.JobStatus(
        job_id=job_id,
        job_type="refresh",
        state=state,
        phase="quellen",
        pid=pid,
        heartbeat_utc=datetime.fromtimestamp(heartbeat, tz=timezone.utc).isoformat(),
        started_at_utc=core_jobs.utc_now_iso(),
        finished_at_utc=None,
        message=None,
        cancel_requested=False,
        sources=[],
    )
    core_jobs.write_status(core_jobs.job_dir(data_dir, job_id), status)


def test_cleanup_jobs_keeps_last_and_running(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    ids = [f"20260712T0{i}0000Z_aaaaa{i}" for i in range(5)]  # aeltester zuerst
    for job_id in ids[:4]:
        _fake_job(data, job_id, core_jobs.STATE_SUCCEEDED)
    # Aeltester Job laeuft noch mit frischem Heartbeat: bleibt trotz Fenster
    _fake_job(data, ids[0], core_jobs.STATE_RUNNING, pid=None)
    _fake_job(data, ids[4], core_jobs.STATE_SUCCEEDED)
    removed, kept = cleanup_jobs(data, keep_last=2, orphan_after_seconds=30)
    assert removed == [ids[2], ids[1]]  # neueste zuerst gelistet, ids[0] laeuft
    assert kept == 3
    assert core_jobs.list_job_ids(data) == [ids[4], ids[3], ids[0]]


def test_cleanup_jobs_removes_orphaned_running_job(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    ids = [f"20260712T0{i}0000Z_bbbbb{i}" for i in range(3)]
    _fake_job(data, ids[0], core_jobs.STATE_RUNNING, heartbeat_age_s=3600)  # verwaist
    for job_id in ids[1:]:
        _fake_job(data, job_id, core_jobs.STATE_SUCCEEDED)
    removed, kept = cleanup_jobs(data, keep_last=2, orphan_after_seconds=30)
    assert removed == [ids[0]]
    assert kept == 2


def test_cleanup_jobs_never_removes_dir_with_living_pid(tmp_path):
    """Lebt die PID eines nicht-terminalen Jobs, bleibt das Verzeichnis —
    auch bei stale Heartbeat (ein haengender Prozess koennte wieder schreiben)."""
    data = tmp_path / "data"
    data.mkdir()
    ids = [f"20260712T0{i}0000Z_ccccc{i}" for i in range(2)]
    _fake_job(
        data, ids[0], core_jobs.STATE_RUNNING, heartbeat_age_s=3600, pid=os.getpid()
    )
    _fake_job(data, ids[1], core_jobs.STATE_SUCCEEDED)
    removed, kept = cleanup_jobs(data, keep_last=1, orphan_after_seconds=30)
    assert removed == []
    assert kept == 2
    assert core_jobs.list_job_ids(data) == [ids[1], ids[0]]
