"""Job-Status-Modell (AD-6): geteilter Kontrakt von Pipeline und API.

Je Job ein Verzeichnis ``data/jobs/<id>/`` mit ``status.json`` (festes
Zustands-Enum queued/running/succeeded/failed/cancelled, Phase, Fortschritt
je Quelle, PID, Heartbeat-Timestamp) und Klartext-Log. Geschrieben wird
atomar via Temp-Datei plus rename. Der Status-Kanal gehoert exklusiv dem
Job-Prozess; die API liest nur (einzige dokumentierte Ausnahme: der finale
Verwaist-failed bei sicher totem PID, siehe ``orphan_reason``).

Die Verwaist-Logik lebt hier, damit Pipeline und API dieselbe Regel teilen:
verwaist = PID tot ODER Heartbeat aelter als die Schwelle aus
``configs/domain.yaml`` (jobs-Sektion, AR-13).
"""

from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from squadvector_core.config import get_configs_dir

JOBS_DIRNAME = "jobs"
# Getrennte Lock-Domaenen (AR-10): ein Vision-Lauf darf einen
# Forecast-Refresh nie blockieren. Die frueher globale ``.lock``-Konvention
# ist damit ersetzt (Story 8.1, T-2).
LOCK_DOMAIN_SNAPSHOT = "snapshot"
LOCK_DOMAIN_VISION = "vision"
LOCK_DOMAINS = (LOCK_DOMAIN_SNAPSHOT, LOCK_DOMAIN_VISION)
# Alt-Dateien der globalen Domaene: liegengebliebene Reste frueherer Laeufe
# liest nach dem Rename niemand mehr, der naechste Lock-Nehmer raeumt sie weg.
LEGACY_LOCK_FILENAMES = (".lock", ".lock.owner")
STATUS_FILENAME = "status.json"
LOG_FILENAME = "job.log"
CANCEL_FILENAME = "cancel"

STATE_QUEUED = "queued"
STATE_RUNNING = "running"
STATE_SUCCEEDED = "succeeded"
STATE_FAILED = "failed"
STATE_CANCELLED = "cancelled"
JOB_STATES = (
    STATE_QUEUED,
    STATE_RUNNING,
    STATE_SUCCEEDED,
    STATE_FAILED,
    STATE_CANCELLED,
)
TERMINAL_STATES = frozenset({STATE_SUCCEEDED, STATE_FAILED, STATE_CANCELLED})

SOURCE_PENDING = "ausstehend"
SOURCE_RUNNING = "laeuft"
SOURCE_OK = "ok"
SOURCE_FAILED = "fehler"
SOURCE_BUDGET_STOP = "budget_stopp"
SOURCE_STATUSES = (
    SOURCE_PENDING,
    SOURCE_RUNNING,
    SOURCE_OK,
    SOURCE_FAILED,
    SOURCE_BUDGET_STOP,
)

# Job-IDs sind sortierbar (UTC-Timestamp) und kollisionsfrei (os.urandom).
# Das Muster ist zugleich der Pfad-Guard: keine Traversal-Argumente.
JOB_ID_PATTERN = re.compile(r"^\d{8}T\d{6}Z_[0-9a-f]{6}$")


class JobStatusError(Exception):
    """status.json fehlt, ist unlesbar oder verletzt das Modell (deutsche Meldung)."""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_job_id(now: datetime | None = None) -> str:
    """``<UTC-Timestamp>_<kurzer Zufall>``: sortierbar und kollisionsfrei."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}_{os.urandom(3).hex()}"


def jobs_dir(data_dir: Path) -> Path:
    return data_dir / JOBS_DIRNAME


def _checked_domain(domain: str) -> str:
    if domain not in LOCK_DOMAINS:
        raise JobStatusError(
            f"Unbekannte Lock-Domaene '{domain}' "
            f"(erwartet: {', '.join(LOCK_DOMAINS)})."
        )
    return domain


def lock_filename(domain: str) -> str:
    """``.snapshot.lock`` bzw. ``.vision.lock`` (Lock-Domaenen, AR-10)."""
    return f".{_checked_domain(domain)}.lock"


def lock_owner_filename(domain: str) -> str:
    """Owner-Datei des Lock-Halters (geschrieben beim Nehmen, geloescht beim
    Freigeben): die flock-freie Probe liest NUR diese Datei."""
    return f"{lock_filename(domain)}.owner"


def job_dir(data_dir: Path, job_id: str) -> Path:
    if not JOB_ID_PATTERN.match(job_id):
        raise JobStatusError(
            f"Ungueltige Job-ID '{job_id}': erwartet wird das Muster "
            "<UTC-Timestamp>Z_<hex>, z. B. 20260712T120000Z_a1b2c3 (keine Pfade)."
        )
    return jobs_dir(data_dir) / job_id


@dataclass
class JobSource:
    """Fortschritt je Quelle: Status, Klartext-Meldung, Kennzahlen, Protokoll-Auszug."""

    name: str
    status: str = SOURCE_PENDING
    message: str = ""
    requests: int = 0
    duration_s: float = 0.0
    protokoll: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "message": self.message,
            "requests": self.requests,
            "duration_s": self.duration_s,
            "protokoll": list(self.protokoll),
        }


@dataclass
class JobStatus:
    """Inhalt von status.json (AD-6): festes Enum, Phase, PID, Heartbeat."""

    job_id: str
    job_type: str
    state: str
    phase: str
    pid: int | None
    heartbeat_utc: str | None
    started_at_utc: str | None
    finished_at_utc: str | None
    message: str | None
    cancel_requested: bool
    sources: list[JobSource] = field(default_factory=list)
    # Numerischer Fortschritt 0.0 bis 1.0 neben der groben Phase (Story 8.2,
    # AR-10). None heisst unbekannt, nie 0 (AR-11): Jobs ohne messbaren
    # Fortschritt setzen ihn nie, alte status.json ohne das Feld parsen weiter.
    fortschritt: float | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "job_type": self.job_type,
            "state": self.state,
            "phase": self.phase,
            "pid": self.pid,
            "heartbeat_utc": self.heartbeat_utc,
            "started_at_utc": self.started_at_utc,
            "finished_at_utc": self.finished_at_utc,
            "message": self.message,
            "cancel_requested": self.cancel_requested,
            "sources": [s.as_dict() for s in self.sources],
            "fortschritt": self.fortschritt,
        }


def _parse_source(raw: Any, origin: str) -> JobSource:
    if not isinstance(raw, dict) or not isinstance(raw.get("name"), str):
        raise JobStatusError(f"{origin}: Quellen-Eintrag ohne gueltigen Namen.")
    status = raw.get("status", SOURCE_PENDING)
    if status not in SOURCE_STATUSES:
        raise JobStatusError(
            f"{origin}: unbekannter Quellen-Status '{status}' "
            f"(erwartet: {', '.join(SOURCE_STATUSES)})."
        )
    protokoll = raw.get("protokoll", [])
    if not isinstance(protokoll, list) or any(not isinstance(z, str) for z in protokoll):
        raise JobStatusError(f"{origin}: protokoll muss eine Liste von Zeilen sein.")
    try:
        requests = int(raw.get("requests", 0))
        duration_s = float(raw.get("duration_s", 0.0))
    except (TypeError, ValueError) as exc:
        raise JobStatusError(f"{origin}: requests/duration_s sind keine Zahlen.") from exc
    return JobSource(
        name=raw["name"],
        status=status,
        message=str(raw.get("message", "") or ""),
        requests=requests,
        duration_s=duration_s,
        protokoll=list(protokoll),
    )


def parse_status(data: Any, origin: str) -> JobStatus:
    if not isinstance(data, dict):
        raise JobStatusError(f"{origin}: erwartet ein JSON-Objekt.")
    for key in ("job_id", "job_type", "state", "phase"):
        if not isinstance(data.get(key), str) or not data[key]:
            raise JobStatusError(f"{origin}: Pflichtfeld '{key}' fehlt oder ist leer.")
    if data["state"] not in JOB_STATES:
        raise JobStatusError(
            f"{origin}: unbekannter Zustand '{data['state']}' "
            f"(erwartet: {', '.join(JOB_STATES)})."
        )
    pid = data.get("pid")
    if pid is not None and (
        isinstance(pid, bool) or not isinstance(pid, int) or pid < 1
    ):
        raise JobStatusError(f"{origin}: pid muss eine Ganzzahl >= 1 oder null sein.")
    sources_raw = data.get("sources", [])
    if not isinstance(sources_raw, list):
        raise JobStatusError(f"{origin}: sources muss eine Liste sein.")
    fortschritt = data.get("fortschritt")
    if fortschritt is not None:
        if (
            isinstance(fortschritt, bool)
            or not isinstance(fortschritt, (int, float))
            or not 0.0 <= float(fortschritt) <= 1.0
        ):
            raise JobStatusError(
                f"{origin}: fortschritt muss eine Zahl zwischen 0.0 und 1.0 "
                "oder null sein (null heisst unbekannt)."
            )
        fortschritt = float(fortschritt)
    return JobStatus(
        job_id=data["job_id"],
        job_type=data["job_type"],
        state=data["state"],
        phase=data["phase"],
        pid=pid,
        heartbeat_utc=data.get("heartbeat_utc"),
        started_at_utc=data.get("started_at_utc"),
        finished_at_utc=data.get("finished_at_utc"),
        message=data.get("message"),
        cancel_requested=bool(data.get("cancel_requested", False)),
        sources=[_parse_source(s, origin) for s in sources_raw],
        fortschritt=fortschritt,
    )


def write_status(directory: Path, status: JobStatus) -> None:
    """Atomarer Status-Schreiber: Temp-Datei im selben Verzeichnis, dann rename."""
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / STATUS_FILENAME
    # PID allein reicht nicht: zwei API-Threadpool-Threads teilen die PID,
    # deshalb Thread-ID plus Zufall gegen Temp-Namens-Kollisionen.
    tmp_path = target.with_name(
        f".{STATUS_FILENAME}.tmp-{os.getpid()}-{threading.get_ident()}-{os.urandom(2).hex()}"
    )
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(status.as_dict(), handle, ensure_ascii=False, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target)


def read_status(directory: Path) -> JobStatus:
    path = directory / STATUS_FILENAME
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise JobStatusError(
            f"Job {directory.name}: {STATUS_FILENAME} fehlt unter {directory}."
        ) from exc
    except OSError as exc:
        raise JobStatusError(
            f"Job {directory.name}: {STATUS_FILENAME} ist nicht lesbar: {exc}"
        ) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise JobStatusError(
            f"Job {directory.name}: {STATUS_FILENAME} ist kein gueltiges JSON: {exc}"
        ) from exc
    return parse_status(data, origin=f"Job {directory.name}")


def list_job_ids(data_dir: Path) -> list[str]:
    """Vorhandene Job-Verzeichnisse, neueste zuerst (IDs sind sortierbar)."""
    root = jobs_dir(data_dir)
    if not root.is_dir():
        return []
    return sorted(
        (p.name for p in root.iterdir() if p.is_dir() and JOB_ID_PATTERN.match(p.name)),
        reverse=True,
    )


def probe_lock_owner(data_dir: Path, *, domain: str = LOCK_DOMAIN_SNAPSHOT) -> str | None:
    """Nicht-blockierende Probe des Single-Flight-Locks (nur lesend).

    Liest AUSSCHLIESSLICH die Owner-Datei der Domaene — kein
    flock: die Probe kann einen echten, parallel anlaufenden Start nie
    faelschlich verdraengen. Der Lock-Halter (pipeline_lock) schreibt die
    Datei atomar beim Nehmen und loescht sie beim Freigeben. Eine
    verwaiste Owner-Datei (PID tot) gilt als frei; unlesbarer Inhalt
    ebenfalls — das echte flock im Job-Prozess bleibt der Schiedsrichter,
    der Verlierer endet als failed-Job mit deutscher Meldung.
    """
    path = jobs_dir(data_dir) / lock_owner_filename(domain)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    owner = data.get("owner")
    pid = data.get("pid")
    if not isinstance(owner, str) or not owner:
        return None
    if (
        isinstance(pid, int)
        and not isinstance(pid, bool)
        and pid >= 1
        and not pid_alive(pid)
    ):
        return None  # verwaiste Owner-Datei: der Halter lebt nicht mehr
    return owner


def pid_alive(pid: int) -> bool:
    """Signal 0 plus Zombie-Erkennung: existiert der Prozess wirklich noch?

    EPERM heisst lebt. Ein Zombie (Feld 3 in ``/proc/<pid>/stat`` ist 'Z')
    zaehlt als tot: er tut nie wieder etwas, nur der Parent hat ihn noch
    nicht gewartet — os.kill(pid, 0) allein wuerde ihn ewig als lebendig
    melden. Linux-only ist ok (WSL2 ist Linux); bei Lesefehlern gilt
    konservativ lebendig.
    """
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace")
        # Feld 3 steht hinter dem geklammerten Kommando-Namen (der selbst
        # Klammern und Leerzeichen enthalten kann): ab der letzten ')'.
        state = stat.rpartition(")")[2].split()[0]
    except (OSError, IndexError):
        return True  # konservativ: ohne lesbares /proc gilt der Prozess als lebendig
    return state != "Z"


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def orphan_reason(
    status: JobStatus, *, orphan_after_seconds: float, now: datetime | None = None
) -> str | None:
    """Verwaist-Pruefung (nur lesend): Klartext-Grund oder None.

    Verwaist = nicht-terminaler Zustand UND (PID tot ODER Heartbeat aelter
    als die Schwelle bzw. unlesbar). Terminale Jobs sind nie verwaist.
    """
    if status.state in TERMINAL_STATES:
        return None
    if status.pid is not None and not pid_alive(status.pid):
        return (
            f"verwaist: Prozess {status.pid} laeuft nicht mehr, "
            "der Job hat keinen Endzustand geschrieben."
        )
    heartbeat = _parse_iso(status.heartbeat_utc)
    if heartbeat is None:
        return "verwaist: status.json traegt keinen lesbaren Heartbeat."
    age = ((now or datetime.now(timezone.utc)) - heartbeat).total_seconds()
    if age > orphan_after_seconds:
        return (
            f"verwaist: letzter Heartbeat vor {age:.0f}s "
            f"(Schwelle {orphan_after_seconds:.0f}s)."
        )
    return None


def orphaned_status(status: JobStatus, reason: str) -> JobStatus:
    """Ueberlagerung fuer die Anzeige: failed mit Verwaist-Grund."""
    return replace(
        status,
        state=STATE_FAILED,
        message=reason,
        finished_at_utc=status.finished_at_utc or utc_now_iso(),
    )


@dataclass(frozen=True)
class JobsConfig:
    """jobs-Sektion aus configs/domain.yaml (AR-13, genau eine Quelle)."""

    heartbeat_seconds: float
    orphan_after_seconds: float
    keep_last: int


_JOBS_DEFAULTS = JobsConfig(heartbeat_seconds=5.0, orphan_after_seconds=30.0, keep_last=10)


def load_jobs_config() -> JobsConfig:
    """Laedt die jobs-Sektion; fehlt sie, gelten die dokumentierten Startwerte.

    Kaputte Werte sind ein deutscher Config-Fehler, kein stiller Default.
    """
    path = get_configs_dir() / "domain.yaml"
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise JobStatusError(
            f"configs/domain.yaml fehlt oder ist nicht lesbar ({path}): {exc}"
        ) from exc
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise JobStatusError(f"configs/domain.yaml ist kein gueltiges YAML: {exc}") from exc
    if not isinstance(data, dict) or "jobs" not in data:
        return _JOBS_DEFAULTS
    section = data["jobs"]
    if not isinstance(section, dict):
        raise JobStatusError("configs/domain.yaml: Abschnitt 'jobs' muss ein Mapping sein.")
    values: dict[str, float] = {}
    for key in ("heartbeat_seconds", "orphan_after_seconds"):
        value = section.get(key)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
            raise JobStatusError(
                f"configs/domain.yaml: jobs.{key} muss eine Zahl groesser 0 sein."
            )
        values[key] = float(value)
    keep_last = section.get("jobs_keep_last")
    if not isinstance(keep_last, int) or isinstance(keep_last, bool) or keep_last < 1:
        raise JobStatusError(
            "configs/domain.yaml: jobs.jobs_keep_last muss eine Ganzzahl >= 1 sein."
        )
    return JobsConfig(
        heartbeat_seconds=values["heartbeat_seconds"],
        orphan_after_seconds=values["orphan_after_seconds"],
        keep_last=keep_last,
    )
