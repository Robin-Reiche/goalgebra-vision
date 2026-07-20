"""Tests fuer das Job-Status-Modell (AD-6): atomares Schreiben/Lesen,
Verwaist-Logik (PID via os.kill(pid, 0), Heartbeat-Schwelle) und den
jobs-Config-Loader aus configs/domain.yaml."""

import json
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from squadvector_core import jobs


def make_status(**overrides) -> jobs.JobStatus:
    base = dict(
        job_id="20260712T120000Z_a1b2c3",
        job_type="refresh",
        state=jobs.STATE_RUNNING,
        phase="quellen",
        pid=os.getpid(),
        heartbeat_utc=jobs.utc_now_iso(),
        started_at_utc=jobs.utc_now_iso(),
        finished_at_utc=None,
        message=None,
        cancel_requested=False,
        sources=[jobs.JobSource(name="espn")],
    )
    base.update(overrides)
    return jobs.JobStatus(**base)


def test_new_job_id_matches_pattern_and_sorts():
    early = jobs.new_job_id(datetime(2026, 7, 12, 8, 0, 0, tzinfo=timezone.utc))
    late = jobs.new_job_id(datetime(2026, 7, 12, 9, 0, 0, tzinfo=timezone.utc))
    assert jobs.JOB_ID_PATTERN.match(early)
    assert jobs.JOB_ID_PATTERN.match(late)
    assert early < late


def test_job_dir_rejects_path_traversal(tmp_path):
    with pytest.raises(jobs.JobStatusError, match="Ungueltige Job-ID"):
        jobs.job_dir(tmp_path, "../../etc")


def test_write_and_read_status_roundtrip(tmp_path):
    status = make_status()
    jobs.write_status(tmp_path / "j1", status)
    loaded = jobs.read_status(tmp_path / "j1")
    assert loaded.as_dict() == status.as_dict()
    # Atomar: keine Temp-Datei bleibt liegen.
    assert [p.name for p in (tmp_path / "j1").iterdir()] == [jobs.STATUS_FILENAME]


def test_read_status_missing_and_broken_json(tmp_path):
    with pytest.raises(jobs.JobStatusError, match="status.json fehlt"):
        jobs.read_status(tmp_path / "fehlt")
    broken = tmp_path / "kaputt"
    broken.mkdir()
    (broken / jobs.STATUS_FILENAME).write_text("{halb", encoding="utf-8")
    with pytest.raises(jobs.JobStatusError, match="kein gueltiges JSON"):
        jobs.read_status(broken)


def test_parse_status_rejects_unknown_state(tmp_path):
    data = make_status().as_dict()
    data["state"] = "exploded"
    with pytest.raises(jobs.JobStatusError, match="unbekannter Zustand"):
        jobs.parse_status(data, origin="Test")


def test_parse_status_rejects_unknown_source_status():
    data = make_status().as_dict()
    data["sources"][0]["status"] = "vielleicht"
    with pytest.raises(jobs.JobStatusError, match="unbekannter Quellen-Status"):
        jobs.parse_status(data, origin="Test")


def test_parse_status_without_fortschritt_is_none(tmp_path):
    """Rueckwaertskompatibel (Story 8.2): eine alte status.json ohne das
    Feld parst weiter und liefert None — unbekannt, nicht 0 (AR-11)."""
    data = make_status().as_dict()
    del data["fortschritt"]
    assert jobs.parse_status(data, origin="Test").fortschritt is None


def test_status_carries_fortschritt_through_roundtrip(tmp_path):
    status = make_status(fortschritt=0.25)
    jobs.write_status(tmp_path / "j1", status)
    assert jobs.read_status(tmp_path / "j1").fortschritt == 0.25
    assert status.as_dict()["fortschritt"] == 0.25


@pytest.mark.parametrize("wert", [1.5, -0.1, "viel", True])
def test_parse_status_rejects_invalid_fortschritt(wert):
    data = make_status().as_dict()
    data["fortschritt"] = wert
    with pytest.raises(jobs.JobStatusError, match="fortschritt"):
        jobs.parse_status(data, origin="Test")


def test_list_job_ids_newest_first(tmp_path):
    for job_id in ("20260712T080000Z_aaaaaa", "20260712T090000Z_bbbbbb"):
        jobs.write_status(
            jobs.job_dir(tmp_path, job_id), make_status(job_id=job_id)
        )
    (tmp_path / "jobs" / "kein-job").mkdir()  # unpassende Namen fallen raus
    assert jobs.list_job_ids(tmp_path) == [
        "20260712T090000Z_bbbbbb",
        "20260712T080000Z_aaaaaa",
    ]


def test_pid_alive_for_live_and_dead_process():
    assert jobs.pid_alive(os.getpid()) is True
    proc = subprocess.Popen(["sleep", "0"])
    proc.wait()
    assert jobs.pid_alive(proc.pid) is False


def test_pid_alive_zombie_counts_as_dead():
    """Echter Zombie: Kind beendet sich, wird aber nicht gewartet —
    os.kill(pid, 0) sieht es noch, /proc meldet 'Z', pid_alive sagt tot."""
    proc = subprocess.Popen(["sleep", "0"])
    try:
        deadline = time.monotonic() + 5.0
        state = ""
        while time.monotonic() < deadline:
            stat = Path(f"/proc/{proc.pid}/stat").read_text(encoding="ascii")
            state = stat.rpartition(")")[2].split()[0]
            if state == "Z":
                break
            time.sleep(0.02)
        assert state == "Z"  # ohne wait() bleibt das Kind ein Zombie
        assert jobs.pid_alive(proc.pid) is False
    finally:
        proc.wait()


def test_parse_status_rejects_pid_below_one():
    data = make_status().as_dict()
    data["pid"] = 0
    with pytest.raises(jobs.JobStatusError, match="pid muss eine Ganzzahl >= 1"):
        jobs.parse_status(data, origin="Test")


def test_write_status_concurrent_threads_leave_single_clean_file(tmp_path):
    """Temp-Namen tragen Thread-ID plus Zufall: parallele Schreiber in
    einem Prozess kollidieren nicht, es bleibt genau eine status.json."""
    directory = tmp_path / "j1"
    errors: list[Exception] = []

    def worker(tag: str) -> None:
        try:
            for _ in range(25):
                jobs.write_status(directory, make_status(message=tag))
        except Exception as exc:  # noqa: BLE001 - Testfehler einsammeln
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(f"t{i}",)) for i in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    loaded = jobs.read_status(directory)
    assert loaded.message in {f"t{i}" for i in range(4)}
    assert [p.name for p in directory.iterdir()] == [jobs.STATUS_FILENAME]


def _write_owner_file(tmp_path, owner: str, pid: int) -> None:
    root = tmp_path / "jobs"
    root.mkdir(exist_ok=True)
    (root / jobs.lock_owner_filename("snapshot")).write_text(
        json.dumps({"owner": owner, "pid": pid}), encoding="utf-8"
    )


def test_probe_lock_owner_reads_owner_file_with_live_pid(tmp_path):
    assert jobs.probe_lock_owner(tmp_path) is None  # keine Owner-Datei: frei
    _write_owner_file(tmp_path, "job:20260712T120000Z_a1b2c3", os.getpid())
    assert jobs.probe_lock_owner(tmp_path) == "job:20260712T120000Z_a1b2c3"


def test_probe_lock_owner_orphaned_or_broken_owner_file_is_free(tmp_path):
    proc = subprocess.Popen(["sleep", "0"])
    proc.wait()
    _write_owner_file(tmp_path, "job:tot", proc.pid)
    assert jobs.probe_lock_owner(tmp_path) is None  # PID tot: gilt als frei
    (tmp_path / "jobs" / jobs.lock_owner_filename("snapshot")).write_text(
        "{kaputt", encoding="utf-8"
    )
    assert jobs.probe_lock_owner(tmp_path) is None  # unlesbar: flock entscheidet


def test_orphan_reason_dead_pid():
    proc = subprocess.Popen(["sleep", "0"])
    proc.wait()
    status = make_status(pid=proc.pid)
    reason = jobs.orphan_reason(status, orphan_after_seconds=30)
    assert reason is not None and "verwaist" in reason


def test_orphan_reason_stale_heartbeat():
    old = (datetime.now(timezone.utc) - timedelta(seconds=120)).isoformat()
    status = make_status(heartbeat_utc=old)
    reason = jobs.orphan_reason(status, orphan_after_seconds=30)
    assert reason is not None and "Heartbeat" in reason


def test_orphan_reason_fresh_running_job_is_none():
    assert jobs.orphan_reason(make_status(), orphan_after_seconds=30) is None


def test_orphan_reason_terminal_job_is_never_orphaned():
    proc = subprocess.Popen(["sleep", "0"])
    proc.wait()
    status = make_status(
        state=jobs.STATE_SUCCEEDED, pid=proc.pid, heartbeat_utc="2020-01-01T00:00:00+00:00"
    )
    assert jobs.orphan_reason(status, orphan_after_seconds=30) is None


def test_orphaned_status_overlays_failed_with_reason():
    overlaid = jobs.orphaned_status(make_status(), "verwaist: Testgrund")
    assert overlaid.state == jobs.STATE_FAILED
    assert overlaid.message == "verwaist: Testgrund"
    assert overlaid.finished_at_utc is not None


def _write_domain(tmp_path, monkeypatch, content: str) -> None:
    cfg = tmp_path / "configs"
    cfg.mkdir(exist_ok=True)
    (cfg / "domain.yaml").write_text(content, encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))


def test_load_jobs_config_reads_section(tmp_path, monkeypatch):
    _write_domain(
        tmp_path,
        monkeypatch,
        "jobs:\n  heartbeat_seconds: 2\n  orphan_after_seconds: 10\n  jobs_keep_last: 4\n",
    )
    config = jobs.load_jobs_config()
    assert config.heartbeat_seconds == 2.0
    assert config.orphan_after_seconds == 10.0
    assert config.keep_last == 4


def test_load_jobs_config_defaults_without_section(tmp_path, monkeypatch):
    _write_domain(tmp_path, monkeypatch, "coverage:\n  voll: 0.9\n")
    config = jobs.load_jobs_config()
    assert config.heartbeat_seconds == 5.0
    assert config.orphan_after_seconds == 30.0
    assert config.keep_last == 10


def test_load_jobs_config_rejects_broken_values(tmp_path, monkeypatch):
    _write_domain(
        tmp_path,
        monkeypatch,
        "jobs:\n  heartbeat_seconds: -1\n  orphan_after_seconds: 10\n  jobs_keep_last: 4\n",
    )
    with pytest.raises(jobs.JobStatusError, match="jobs.heartbeat_seconds"):
        jobs.load_jobs_config()


def test_repo_domain_yaml_carries_jobs_section():
    """Die versionierte configs/domain.yaml traegt die jobs-Sektion (Spec 1.7)."""
    import yaml
    from pathlib import Path

    repo_domain = Path(__file__).resolve().parents[2] / "configs" / "domain.yaml"
    data = yaml.safe_load(repo_domain.read_text(encoding="utf-8"))
    assert set(data["jobs"]) == {
        "heartbeat_seconds",
        "orphan_after_seconds",
        "jobs_keep_last",
    }


def test_status_json_is_json_serialisable_roundtrip():
    payload = json.dumps(make_status().as_dict(), ensure_ascii=False)
    assert "refresh" in payload
