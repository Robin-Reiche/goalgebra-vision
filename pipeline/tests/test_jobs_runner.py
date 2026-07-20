"""Tests fuer den Job-Prozess-Rahmen (AD-6): status.json-Pflege, Heartbeat,
Log, Cancel-Marke und das vereinheitlichte Single-Flight-Lock."""

import logging
import time

import pytest

from squadvector_core import jobs as core_jobs
from squadvector_pipeline.jobs import PipelineLockError, pipeline_lock, read_lock_owner
from squadvector_pipeline.jobs.runner import (
    PROTOKOLL_MAX_ZEILEN,
    JobCancelled,
    JobRunner,
)

JOB_ID = "20260712T120000Z_abc123"


@pytest.fixture
def data_dir(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    return d


def make_runner(data_dir, *, heartbeat_seconds=60.0, sources=("espn",)):
    return JobRunner(
        data_dir,
        JOB_ID,
        job_type="refresh",
        source_names=list(sources),
        heartbeat_seconds=heartbeat_seconds,
        pid=12345,
    )


def read(data_dir):
    return core_jobs.read_status(core_jobs.job_dir(data_dir, JOB_ID))


def test_runner_writes_queued_status_with_pid_and_sources(data_dir):
    runner = make_runner(data_dir)
    runner.start()
    try:
        status = read(data_dir)
        assert status.state == core_jobs.STATE_QUEUED
        assert status.phase == "wartet"
        assert status.pid == 12345
        assert status.heartbeat_utc is not None
        assert [s.name for s in status.sources] == ["espn"]
        assert status.sources[0].status == core_jobs.SOURCE_PENDING
    finally:
        runner.finish_failed("Testende")


def test_runner_full_lifecycle_to_succeeded(data_dir):
    runner = make_runner(data_dir)
    runner.start()
    runner.set_running("quellen")
    runner.source_started("espn")
    assert read(data_dir).sources[0].status == core_jobs.SOURCE_RUNNING
    runner.source_finished(
        "espn",
        status=core_jobs.SOURCE_OK,
        message="2 neue Dateien",
        requests=3,
        duration_s=1.5,
        protokoll=["zeile 1", "zeile 2"],
    )
    runner.set_phase("dq-gate")
    runner.finish_succeeded("Snapshot aktiviert.")
    status = read(data_dir)
    assert status.state == core_jobs.STATE_SUCCEEDED
    assert status.phase == "abgeschlossen"
    assert status.finished_at_utc is not None
    assert status.sources[0].requests == 3
    assert status.sources[0].protokoll == ["zeile 1", "zeile 2"]


def test_heartbeat_thread_refreshes_timestamp(data_dir):
    runner = make_runner(data_dir, heartbeat_seconds=0.05)
    runner.start()
    try:
        first = read(data_dir).heartbeat_utc
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            time.sleep(0.05)
            if read(data_dir).heartbeat_utc != first:
                break
        assert read(data_dir).heartbeat_utc != first
    finally:
        runner.finish_succeeded("fertig")


def test_finish_stops_heartbeat_thread(data_dir):
    runner = make_runner(data_dir, heartbeat_seconds=0.05)
    runner.start()
    runner.finish_succeeded("fertig")
    after = read(data_dir).heartbeat_utc
    time.sleep(0.2)
    assert read(data_dir).heartbeat_utc == after  # kein Schreiber mehr aktiv


def test_check_cancel_raises_at_phase_boundary(data_dir):
    runner = make_runner(data_dir)
    runner.start()
    try:
        runner.check_cancel("quellen")  # keine Marke: kein Abbruch
        (runner.job_dir / core_jobs.CANCEL_FILENAME).touch()
        with pytest.raises(JobCancelled, match="Phasengrenze 'mapping'"):
            runner.check_cancel("mapping")
        runner.set_phase("mapping")
        assert read(data_dir).cancel_requested is True
    finally:
        runner.finish_cancelled("abgebrochen")


def test_set_fortschritt_writes_value_and_clears_to_none(data_dir):
    """Story 8.2: eigener Kanal neben der Phase, None heisst unbekannt (AR-11)."""
    runner = make_runner(data_dir)
    runner.start()
    try:
        assert read(data_dir).fortschritt is None  # nie 0 ohne Messung
        runner.set_fortschritt(0.4)
        assert read(data_dir).fortschritt == 0.4
        assert read(data_dir).phase == "wartet"  # die Phase bleibt unberuehrt
        runner.set_fortschritt(None)
        assert read(data_dir).fortschritt is None
    finally:
        runner.finish_succeeded("fertig")


def test_set_fortschritt_clamps_rounding_artifacts(data_dir):
    """Ein Rundungsartefakt im Aufrufer darf keine kaputte status.json schreiben."""
    runner = make_runner(data_dir)
    runner.start()
    try:
        runner.set_fortschritt(1.0000001)
        assert read(data_dir).fortschritt == 1.0
        runner.set_fortschritt(-0.2)
        assert read(data_dir).fortschritt == 0.0
    finally:
        runner.finish_succeeded("fertig")


def test_source_protokoll_is_capped(data_dir):
    runner = make_runner(data_dir)
    runner.start()
    lines = [f"zeile {i}" for i in range(PROTOKOLL_MAX_ZEILEN + 50)]
    runner.source_finished(
        "espn", status="ok", message="", requests=0, duration_s=0.0, protokoll=lines
    )
    runner.finish_succeeded("fertig")
    protokoll = read(data_dir).sources[0].protokoll
    assert len(protokoll) == PROTOKOLL_MAX_ZEILEN
    assert protokoll[-1] == lines[-1]


def test_attach_log_file_and_capture_source_log(data_dir):
    runner = make_runner(data_dir)
    runner.attach_log_file()
    log = logging.getLogger("squadvector.test")
    try:
        with runner.capture_source_log() as capture:
            log.info("Drossel: 1.0s Pause")
        log.info("nach der Quelle")
    finally:
        # FileHandler wieder abhaengen, sonst leakt er in andere Tests.
        root = logging.getLogger()
        for handler in list(root.handlers):
            if isinstance(handler, logging.FileHandler):
                root.removeHandler(handler)
                handler.close()
    assert any("Drossel" in line for line in capture.lines)
    assert not any("nach der Quelle" in line for line in capture.lines)
    text = (runner.job_dir / core_jobs.LOG_FILENAME).read_text(encoding="utf-8")
    assert "Drossel" in text and "nach der Quelle" in text


def test_pipeline_lock_refuses_second_taker_with_owner(data_dir):
    with pipeline_lock(data_dir, owner="job:abc"):
        assert read_lock_owner(data_dir) == "job:abc"
        with pytest.raises(PipelineLockError, match="job:abc"):
            with pipeline_lock(data_dir, owner="job:xyz"):
                pass
    # Nach Freigabe ist das Lock wieder nehmbar
    with pipeline_lock(data_dir, owner="job:xyz"):
        assert read_lock_owner(data_dir) == "job:xyz"


def test_pipeline_lock_writes_and_removes_owner_file_for_probe(data_dir):
    """Der Halter schreibt die Owner-Datei beim Nehmen und loescht sie beim
    Freigeben: die flock-freie Probe sieht den Besitzer nur waehrenddessen."""
    with pipeline_lock(data_dir, owner="job:abc"):
        assert core_jobs.probe_lock_owner(data_dir) == "job:abc"
        assert (data_dir / "jobs" / core_jobs.lock_owner_filename("snapshot")).is_file()
    assert core_jobs.probe_lock_owner(data_dir) is None
    assert not (data_dir / "jobs" / core_jobs.lock_owner_filename("snapshot")).exists()


def test_lock_domains_do_not_displace_each_other(data_dir):
    """AR-10: ein Vision-Lauf blockiert keinen Forecast-Refresh. Beide Locks
    lassen sich gleichzeitig halten, jedes verweigert nur den zweiten Nehmer
    seiner eigenen Domaene."""
    with pipeline_lock(data_dir, owner="job:refresh", domain="snapshot"):
        with pipeline_lock(data_dir, owner="job:preflight", domain="vision"):
            assert core_jobs.probe_lock_owner(data_dir, domain="snapshot") == "job:refresh"
            assert core_jobs.probe_lock_owner(data_dir, domain="vision") == "job:preflight"
            with pytest.raises(PipelineLockError, match="job:preflight"):
                with pipeline_lock(data_dir, owner="job:zweiter", domain="vision"):
                    pass
        # Vision freigegeben, Snapshot laeuft weiter
        assert core_jobs.probe_lock_owner(data_dir, domain="vision") is None
        assert core_jobs.probe_lock_owner(data_dir, domain="snapshot") == "job:refresh"
    assert (data_dir / "jobs" / ".snapshot.lock").is_file()
    assert (data_dir / "jobs" / ".vision.lock").is_file()


def test_pipeline_lock_removes_legacy_global_lock(data_dir):
    """Liegengebliebene Reste der frueheren globalen .lock-Konvention werden
    beim naechsten Lock-Nehmen entfernt (T-2.6)."""
    root = data_dir / "jobs"
    root.mkdir(parents=True, exist_ok=True)
    (root / ".lock").write_text("alt", encoding="utf-8")
    (root / ".lock.owner").write_text("{}", encoding="utf-8")
    with pipeline_lock(data_dir, owner="job:neu"):
        pass
    assert not (root / ".lock").exists()
    assert not (root / ".lock.owner").exists()


def test_pipeline_lock_rejects_unknown_domain(data_dir):
    with pytest.raises(core_jobs.JobStatusError, match="Lock-Domaene"):
        with pipeline_lock(data_dir, owner="job:abc", domain="quatsch"):
            pass


def test_heartbeat_survives_transient_write_error(data_dir, monkeypatch):
    """Ein einmaliger Schreibfehler (OSError) killt den Heartbeat-Thread
    nicht: der naechste Takt schreibt wieder."""
    import squadvector_pipeline.jobs.runner as runner_mod

    runner = make_runner(data_dir, heartbeat_seconds=0.05)
    runner.start()
    real_write = runner_mod.write_status
    fails = {"verbleibend": 1}

    def flaky(directory, status):
        if fails["verbleibend"]:
            fails["verbleibend"] -= 1
            raise OSError("Platte kurz nicht erreichbar")
        real_write(directory, status)

    monkeypatch.setattr(runner_mod, "write_status", flaky)
    try:
        first = read(data_dir).heartbeat_utc
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            time.sleep(0.05)
            if read(data_dir).heartbeat_utc != first:
                break
        assert fails["verbleibend"] == 0  # der Fehler wurde ausgeloest
        assert read(data_dir).heartbeat_utc != first  # und ueberlebt
    finally:
        runner.finish_succeeded("fertig")


def test_source_finished_rejects_unknown_status(data_dir):
    runner = make_runner(data_dir)
    runner.start()
    try:
        with pytest.raises(ValueError, match="Quellen-Status 'vielleicht'"):
            runner.source_finished(
                "espn",
                status="vielleicht",
                message="",
                requests=0,
                duration_s=0.0,
                protokoll=[],
            )
    finally:
        runner.finish_failed("Testende")


def test_finish_rejects_unknown_state(data_dir):
    runner = make_runner(data_dir)
    runner.start()
    try:
        with pytest.raises(ValueError, match="Job-Zustand 'exploded'"):
            runner.finish("exploded", "kaputt")
    finally:
        runner.finish_failed("Testende")
