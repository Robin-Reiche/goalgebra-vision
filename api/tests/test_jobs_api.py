"""Tests fuer die Jobs-API (AD-6): Re-Discovery aus Fake-Job-Verzeichnissen,
Verwaist-Markierung beim Lesen (Persistenz nur bei sicher totem PID, ohne
TOCTOU-Ueberschreiben echter Endzustaende), Zombie-Reaping der detacht
gestarteten Kinder, Cancel-Datei mit Re-Read, 404/409/422 als problem+json
und der detachte Start (409 ueber Owner-Datei plus aktive Jobs)."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from squadvector_api import main
from squadvector_api.main import app
from squadvector_core import jobs as core_jobs

client = TestClient(app)


def make_status(job_id, *, state="running", pid=None, heartbeat=None, sources=None):
    return core_jobs.JobStatus(
        job_id=job_id,
        job_type="refresh",
        state=state,
        phase="quellen",
        pid=pid if pid is not None else os.getpid(),
        heartbeat_utc=heartbeat or core_jobs.utc_now_iso(),
        started_at_utc=core_jobs.utc_now_iso(),
        finished_at_utc=None,
        message=None,
        cancel_requested=False,
        sources=sources
        or [
            core_jobs.JobSource(
                name="espn", status="laeuft", message="", requests=2, protokoll=["z1"]
            )
        ],
    )


def write_job(data_dir, status):
    core_jobs.write_status(core_jobs.job_dir(data_dir, status.job_id), status)


def dead_pid() -> int:
    proc = subprocess.Popen(["sleep", "0"])
    proc.wait()
    return proc.pid


JOB_A = "20260712T080000Z_aaaaaa"
JOB_B = "20260712T090000Z_bbbbbb"


def test_get_jobs_empty_list(isolated_data_dir):
    response = client.get("/api/jobs")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["jobs"] == []
    assert "snapshot_id" in body["meta"]


def test_get_jobs_rediscovers_from_filesystem_newest_first(isolated_data_dir):
    write_job(isolated_data_dir, make_status(JOB_A, state="succeeded"))
    write_job(isolated_data_dir, make_status(JOB_B))
    # Unlesbarer Rest macht die Liste nicht kaputt
    broken = isolated_data_dir / "jobs" / "20260712T070000Z_cccccc"
    broken.mkdir(parents=True)
    (broken / core_jobs.STATUS_FILENAME).write_text("{halb", encoding="utf-8")

    response = client.get("/api/jobs")
    assert response.status_code == 200
    jobs = response.json()["data"]["jobs"]
    assert [j["job_id"] for j in jobs] == [JOB_B, JOB_A]
    assert jobs[0]["state"] == "running"
    assert jobs[0]["sources"][0]["name"] == "espn"
    assert jobs[0]["sources"][0]["protokoll"] == ["z1"]


def test_get_job_unknown_id_returns_404_problem_json(isolated_data_dir):
    response = client.get("/api/jobs/20260712T080000Z_ffffff")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 404
    assert "Unbekannter Job" in body["detail"]


def test_get_job_invalid_id_returns_404_not_500(isolated_data_dir):
    response = client.get("/api/jobs/..%2Fboese")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


def test_get_job_running_with_live_pid_is_not_orphaned(isolated_data_dir):
    write_job(isolated_data_dir, make_status(JOB_A, pid=os.getpid()))
    response = client.get(f"/api/jobs/{JOB_A}")
    assert response.status_code == 200
    assert response.json()["data"]["state"] == "running"


def test_get_job_passes_fortschritt_through(isolated_data_dir):
    """Story 8.2: das Fortschritts-Feld gehoert in den Job-Vertrag."""
    status = make_status(JOB_A, pid=os.getpid())
    status.fortschritt = 0.5
    write_job(isolated_data_dir, status)
    data = client.get(f"/api/jobs/{JOB_A}").json()["data"]
    assert data["fortschritt"] == 0.5


def test_get_job_without_fortschritt_reports_null(isolated_data_dir):
    """Refresh setzt es nie: null heisst unbekannt, nicht 0 (AR-11)."""
    write_job(isolated_data_dir, make_status(JOB_A, pid=os.getpid()))
    data = client.get(f"/api/jobs/{JOB_A}").json()["data"]
    assert "fortschritt" in data and data["fortschritt"] is None


def test_dead_pid_marks_orphaned_and_persists_final_failed(isolated_data_dir):
    """PID sicher tot: die API ueberlagert nicht nur, sie schreibt den
    finalen failed-Status atomar (dokumentierte Ausnahme laut AC)."""
    write_job(isolated_data_dir, make_status(JOB_A, pid=dead_pid()))
    response = client.get(f"/api/jobs/{JOB_A}")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["state"] == "failed"
    assert "verwaist" in data["message"]
    persisted = json.loads(
        (isolated_data_dir / "jobs" / JOB_A / core_jobs.STATUS_FILENAME).read_text()
    )
    assert persisted["state"] == "failed"
    assert "verwaist" in persisted["message"]


def test_orphan_persistence_toctou_keeps_fresh_terminal_state(
    isolated_data_dir, monkeypatch
):
    """TOCTOU-Fenster: der Job terminiert legitim zwischen Status-Read und
    PID-Pruefung — die API liest erneut und ueberschreibt den echten
    Endzustand NICHT mit failed/verwaist."""
    write_job(isolated_data_dir, make_status(JOB_A, state="succeeded"))
    stale_running = make_status(JOB_A, state="running", pid=dead_pid())
    real_read = core_jobs.read_status
    calls = {"n": 0}

    def fake_read(directory):
        calls["n"] += 1
        if calls["n"] == 1:
            return stale_running  # veralteter erster Read (running, PID tot)
        return real_read(directory)

    monkeypatch.setattr(core_jobs, "read_status", fake_read)
    response = client.get(f"/api/jobs/{JOB_A}")
    assert response.status_code == 200
    assert response.json()["data"]["state"] == "succeeded"
    assert calls["n"] >= 2  # der zweite Read hat entschieden
    persisted = json.loads(
        (isolated_data_dir / "jobs" / JOB_A / core_jobs.STATUS_FILENAME).read_text()
    )
    assert persisted["state"] == "succeeded"
    assert persisted["message"] is None  # kein verwaist-Ueberschreiben


def test_stale_heartbeat_with_live_pid_overlays_but_does_not_persist(isolated_data_dir):
    """Heartbeat alt, Prozess lebt (haengt): Anzeige failed/verwaist, aber
    der Status-Kanal bleibt dem Job-Prozess (keine Persistenz)."""
    old = (datetime.now(timezone.utc) - timedelta(seconds=600)).isoformat()
    write_job(isolated_data_dir, make_status(JOB_A, pid=os.getpid(), heartbeat=old))
    response = client.get(f"/api/jobs/{JOB_A}")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["state"] == "failed"
    assert "verwaist" in data["message"]
    persisted = json.loads(
        (isolated_data_dir / "jobs" / JOB_A / core_jobs.STATUS_FILENAME).read_text()
    )
    assert persisted["state"] == "running"  # nicht persistiert


def test_terminal_job_is_never_marked_orphaned(isolated_data_dir):
    write_job(
        isolated_data_dir,
        make_status(JOB_A, state="succeeded", pid=dead_pid(), heartbeat="2020-01-01T00:00:00+00:00"),
    )
    response = client.get(f"/api/jobs/{JOB_A}")
    assert response.json()["data"]["state"] == "succeeded"


def test_cancel_running_job_writes_cancel_file(isolated_data_dir):
    write_job(isolated_data_dir, make_status(JOB_A))
    response = client.post(f"/api/jobs/{JOB_A}/cancel")
    assert response.status_code == 200
    assert response.json()["data"]["cancel_requested"] is True
    assert (isolated_data_dir / "jobs" / JOB_A / core_jobs.CANCEL_FILENAME).exists()
    # status.json selbst bleibt unangetastet (Status-Kanal gehoert dem Job)
    persisted = json.loads(
        (isolated_data_dir / "jobs" / JOB_A / core_jobs.STATUS_FILENAME).read_text()
    )
    assert persisted["cancel_requested"] is False


def test_cancel_terminal_job_returns_409(isolated_data_dir):
    write_job(isolated_data_dir, make_status(JOB_A, state="succeeded"))
    response = client.post(f"/api/jobs/{JOB_A}/cancel")
    assert response.status_code == 409
    assert "bereits beendet" in response.json()["detail"]


def test_cancel_unknown_job_returns_404(isolated_data_dir):
    response = client.post("/api/jobs/20260712T080000Z_ffffff/cancel")
    assert response.status_code == 404


def test_cancel_race_terminal_after_marker_returns_409_and_removes_marker(
    isolated_data_dir, monkeypatch
):
    """Wird der Job zwischen Pruefung und Cancel-Marke terminal, nimmt der
    Re-Read die wirkungslose Marke zurueck und antwortet 409."""
    write_job(isolated_data_dir, make_status(JOB_A, state="succeeded"))
    stale_running = make_status(JOB_A)
    real_read = core_jobs.read_status
    calls = {"n": 0}

    def fake_read(directory):
        calls["n"] += 1
        if calls["n"] == 1:
            return stale_running  # Vor-Pruefung sieht noch running
        return real_read(directory)

    monkeypatch.setattr(core_jobs, "read_status", fake_read)
    response = client.post(f"/api/jobs/{JOB_A}/cancel")
    assert response.status_code == 409
    assert "bereits beendet" in response.json()["detail"]
    assert not (isolated_data_dir / "jobs" / JOB_A / core_jobs.CANCEL_FILENAME).exists()


def write_owner_file(data_dir, owner: str, pid: int) -> None:
    jobs_root = data_dir / "jobs"
    jobs_root.mkdir(exist_ok=True)
    (jobs_root / core_jobs.lock_owner_filename("snapshot")).write_text(
        json.dumps({"owner": owner, "pid": pid}), encoding="utf-8"
    )


def test_post_refresh_returns_409_with_owner_from_owner_file(isolated_data_dir):
    """Die Probe liest nur die Owner-Datei des Lock-Halters (kein flock):
    409 nennt die laufende Job-ID."""
    write_owner_file(isolated_data_dir, "job:20260712T099999Z_dddddd", os.getpid())
    response = client.post("/api/jobs/refresh", json={})
    assert response.status_code == 409
    assert response.headers["content-type"].startswith("application/problem+json")
    detail = response.json()["detail"]
    assert "bereits aktiv" in detail
    assert "20260712T099999Z_dddddd" in detail


def test_post_refresh_returns_409_with_active_job_from_filesystem(isolated_data_dir):
    """Kaltstart-Fenster (noch kein Lock genommen): ein nicht-terminaler,
    nicht-verwaister Job im Dateisystem blockiert den Doppel-Start."""
    write_job(isolated_data_dir, make_status(JOB_A, pid=os.getpid()))
    response = client.post("/api/jobs/refresh", json={})
    assert response.status_code == 409
    assert JOB_A in response.json()["detail"]


@pytest.mark.parametrize("source", ["-espn", "   ", "espn;rm", "a/b", "--source"])
def test_post_refresh_rejects_invalid_source_names(isolated_data_dir, source):
    response = client.post("/api/jobs/refresh", json={"source": source})
    assert response.status_code == 422
    assert "Quellen-Name" in response.json()["detail"]


# Der Fake-Job traegt die PID des Eltern-Prozesses (lebt sicher waehrend
# des Tests): das Kind darf sofort beenden, ohne dass die Verwaist-Logik
# den queued-Status ueberlagert.
FAKE_JOB_SCRIPT = """\
import os, sys
from squadvector_core import jobs
from squadvector_core.config import get_data_dir

job_id = sys.argv[1]
status = jobs.JobStatus(
    job_id=job_id, job_type="refresh", state="queued", phase="wartet",
    pid=os.getppid(), heartbeat_utc=jobs.utc_now_iso(),
    started_at_utc=jobs.utc_now_iso(), finished_at_utc=None, message=None,
    cancel_requested=False,
    sources=[jobs.JobSource(name=s) for s in sys.argv[2:]],
)
jobs.write_status(jobs.job_dir(get_data_dir(), job_id), status)
print("Fake-Job gestartet")
"""


def fake_command_for(script):
    def fake_command(job_id, source):
        args = [sys.executable, "-c", script, job_id]
        if source:
            args.append(source)
        return args

    return fake_command


def test_post_refresh_spawns_detached_process_and_returns_status(
    isolated_data_dir, monkeypatch
):
    """Der echte Popen-Detach-Pfad mit einem Fake-Job-Kommando: die Antwort
    traegt den vom Job-Prozess geschriebenen queued-Status."""
    monkeypatch.setattr(main, "_refresh_command", fake_command_for(FAKE_JOB_SCRIPT))
    response = client.post("/api/jobs/refresh", json={"source": "espn"})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["state"] == "queued"
    assert data["job_type"] == "refresh"
    assert [s["name"] for s in data["sources"]] == ["espn"]
    job_dir = isolated_data_dir / "jobs" / data["job_id"]
    assert (job_dir / core_jobs.STATUS_FILENAME).is_file()
    # stdout des Subprozesses landet im Klartext-Log
    assert "Fake-Job gestartet" in (job_dir / core_jobs.LOG_FILENAME).read_text()


def test_post_refresh_ignores_orphaned_owner_file(isolated_data_dir, monkeypatch):
    """Eine liegengebliebene Owner-Datei mit toter PID (Crash des Halters)
    blockiert den Start nicht."""
    write_owner_file(isolated_data_dir, "job:20260712T099999Z_dddddd", dead_pid())
    monkeypatch.setattr(main, "_refresh_command", fake_command_for(FAKE_JOB_SCRIPT))
    response = client.post("/api/jobs/refresh", json={})
    assert response.status_code == 200
    assert response.json()["data"]["state"] == "queued"


def test_post_refresh_without_status_json_returns_synthetic_queued(
    isolated_data_dir, monkeypatch
):
    """Start-Timeout ohne status.json ist kein 500: die Antwort ist ein
    synthetischer queued-Status mit Hinweis, der Prozess laeuft weiter und
    wird ueber die Liste sichtbar."""
    monkeypatch.setattr(main, "_JOB_START_TIMEOUT_S", 0.3)
    monkeypatch.setattr(
        main, "_refresh_command", lambda job_id, source: [sys.executable, "-c", "pass"]
    )
    response = client.post("/api/jobs/refresh", json={})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["state"] == "queued"
    assert data["job_id"]
    assert "Start dauert laenger" in data["message"]
    assert data["sources"] == []


def _proc_state(pid: int) -> str | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except OSError:
        return None
    return stat.rpartition(")")[2].split()[0]


def test_spawned_children_are_reaped_no_zombies(isolated_data_dir, monkeypatch):
    """Detacht gestartete Kinder werden bei Job-Reads nicht-blockierend
    gewartet (poll): kein Zombie bleibt am API-Prozess haengen."""
    monkeypatch.setattr(main, "_JOB_START_TIMEOUT_S", 0.3)
    monkeypatch.setattr(
        main, "_refresh_command", lambda job_id, source: [sys.executable, "-c", "pass"]
    )
    response = client.post("/api/jobs/refresh", json={})
    assert response.status_code == 200
    spawned = [proc for proc in main._spawned_jobs]
    assert spawned, "der gestartete Prozess muss registriert sein"
    pid = spawned[-1].pid
    # Kind beendet sich; ohne Reaping bliebe es als Zombie ('Z') haengen.
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline and _proc_state(pid) not in ("Z", None):
        time.sleep(0.05)
    client.get("/api/jobs")  # Job-Read reapt nicht-blockierend
    assert all(proc.pid != pid for proc in main._spawned_jobs)
    assert _proc_state(pid) is None  # vollstaendig gewartet, kein Zombie
