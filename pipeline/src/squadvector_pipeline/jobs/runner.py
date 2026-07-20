"""Job-Prozess-Rahmen (AD-6): status.json-Pflege, Heartbeat, Log, Cancel.

Der JobRunner gehoert dem Job-Prozess: er ist der EINZIGE Schreiber von
``data/jobs/<id>/status.json`` (atomar via core.jobs.write_status) und des
Klartext-Logs ``job.log``. Ein daemon-Heartbeat-Thread erneuert den
Heartbeat-Timestamp; die API erkennt ausbleibende Heartbeats als verwaist.
Abbruch ist kooperativ: die API schreibt ``data/jobs/<id>/cancel``, der
Runner prueft die Marke an Phasengrenzen (``check_cancel``) — nach dem
DQ-Gate prueft niemand mehr (Point of no Return, siehe refresh).
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from squadvector_core.jobs import (
    CANCEL_FILENAME,
    JOB_STATES,
    LOG_FILENAME,
    STATE_CANCELLED,
    STATE_FAILED,
    STATE_QUEUED,
    STATE_RUNNING,
    STATE_SUCCEEDED,
    SOURCE_RUNNING,
    SOURCE_STATUSES,
    JobSource,
    JobStatus,
    job_dir,
    utc_now_iso,
    write_status,
)

log = logging.getLogger("squadvector.jobs")

# Protokoll-Auszug je Quelle in status.json: die letzten N Zeilen reichen
# fuer die aufklappbare Log-Ansicht, das volle Protokoll steht in job.log.
PROTOKOLL_MAX_ZEILEN = 100


class JobCancelled(Exception):
    """Kooperativer Abbruch an einer Phasengrenze (Cancel-Datei gesetzt)."""


class _SourceLogHandler(logging.Handler):
    """Sammelt Log-Zeilen waehrend eines Quell-Laufs (Protokoll je Quelle).

    Deque mit maxlen schon im emit: eine gespraechige Quelle kann den
    Speicher nicht mit Millionen Zeilen fuellen, das volle Protokoll
    steht ohnehin in job.log.
    """

    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.lines: deque[str] = deque(maxlen=PROTOKOLL_MAX_ZEILEN)
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.lines.append(self.format(record))
        except Exception:  # noqa: BLE001 - Logging darf den Lauf nie brechen
            pass


class JobRunner:
    """Rahmen fuer genau einen Job-Prozess (Verzeichnis, Status, Heartbeat)."""

    def __init__(
        self,
        data_dir: Path,
        job_id: str,
        *,
        job_type: str,
        source_names: list[str],
        heartbeat_seconds: float,
        pid: int,
    ) -> None:
        self.job_dir = job_dir(data_dir, job_id)
        self.heartbeat_seconds = heartbeat_seconds
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._status = JobStatus(
            job_id=job_id,
            job_type=job_type,
            state=STATE_QUEUED,
            phase="wartet",
            pid=pid,
            heartbeat_utc=utc_now_iso(),
            started_at_utc=utc_now_iso(),
            finished_at_utc=None,
            message=None,
            cancel_requested=False,
            sources=[JobSource(name=name) for name in source_names],
        )

    # -- Status-Kanal (exklusiv dieser Prozess) ----------------------------

    def _write(self) -> None:
        self._status.heartbeat_utc = utc_now_iso()
        self._status.cancel_requested = self.cancel_requested()
        write_status(self.job_dir, self._status)

    def start(self) -> None:
        """Schreibt den queued-Status und startet den Heartbeat-Thread."""
        with self._lock:
            self._write()
        self._thread = threading.Thread(
            target=self._heartbeat_loop, name="job-heartbeat", daemon=True
        )
        self._thread.start()

    def _heartbeat_loop(self) -> None:
        while not self._stop.wait(self.heartbeat_seconds):
            with self._lock:
                try:
                    self._write()
                except OSError as exc:
                    # Ein transienter Schreibfehler (volle Platte, kurzes
                    # I/O-Problem) darf den Heartbeat-Thread nie beenden:
                    # der naechste Takt versucht es erneut.
                    log.warning("Heartbeat-Schreiben fehlgeschlagen: %s", exc)

    def set_running(self, phase: str) -> None:
        with self._lock:
            self._status.state = STATE_RUNNING
            self._status.phase = phase
            self._write()

    def set_phase(self, phase: str) -> None:
        with self._lock:
            self._status.phase = phase
            self._write()

    def set_fortschritt(self, wert: float | None) -> None:
        """Numerischer Fortschritt 0.0 bis 1.0; None heisst unbekannt (AR-11).

        Geklemmt statt geworfen: ein Rundungsartefakt im Aufrufer
        (verarbeitet/gesamt knapp ueber 1.0) darf einen langen Lauf nicht
        beenden, eine kaputte status.json waere aber ein echter Schaden.
        """
        with self._lock:
            self._status.fortschritt = None if wert is None else min(1.0, max(0.0, float(wert)))
            self._write()

    def _source(self, name: str) -> JobSource:
        for source in self._status.sources:
            if source.name == name:
                return source
        raise KeyError(name)

    def source_started(self, name: str) -> None:
        with self._lock:
            self._source(name).status = SOURCE_RUNNING
            self._write()

    def source_finished(
        self,
        name: str,
        *,
        status: str,
        message: str,
        requests: int,
        duration_s: float,
        protokoll: list[str] | deque[str],
    ) -> None:
        # Enum-Guard am Schreibkanal: ein Tippfehler im Aufrufer wuerde sonst
        # erst beim naechsten parse_status als kaputte status.json auffallen.
        if status not in SOURCE_STATUSES:
            raise ValueError(
                f"Unbekannter Quellen-Status '{status}' "
                f"(erwartet: {', '.join(SOURCE_STATUSES)})."
            )
        with self._lock:
            source = self._source(name)
            source.status = status
            source.message = message
            source.requests = requests
            source.duration_s = duration_s
            source.protokoll = list(protokoll)[-PROTOKOLL_MAX_ZEILEN:]
            self._write()

    def finish(self, state: str, message: str, *, phase: str | None = None) -> None:
        """Terminaler Zustand; danach schreibt dieser Prozess nichts mehr."""
        if state not in JOB_STATES:
            raise ValueError(
                f"Unbekannter Job-Zustand '{state}' (erwartet: {', '.join(JOB_STATES)})."
            )
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.heartbeat_seconds + 1)
        with self._lock:
            self._status.state = state
            if phase is not None:
                self._status.phase = phase
            self._status.message = message
            self._status.finished_at_utc = utc_now_iso()
            self._write()

    def finish_succeeded(self, message: str) -> None:
        self.finish(STATE_SUCCEEDED, message, phase="abgeschlossen")

    def finish_failed(self, message: str) -> None:
        self.finish(STATE_FAILED, message)

    def finish_cancelled(self, message: str) -> None:
        self.finish(STATE_CANCELLED, message)

    # -- Kooperativer Abbruch ----------------------------------------------

    def cancel_requested(self) -> bool:
        return (self.job_dir / CANCEL_FILENAME).exists()

    def check_cancel(self, phase: str) -> None:
        """Phasengrenzen-Poll: Cancel-Marke gesetzt -> JobCancelled."""
        if self.cancel_requested():
            raise JobCancelled(
                f"Abbruch angefordert, der Job endet an der Phasengrenze '{phase}'."
            )

    # -- Log ----------------------------------------------------------------

    def attach_log_file(self) -> None:
        """Haengt job.log als Handler an den Root-Logger (Klartext-Log).

        Append-Modus: bei API-Start zeigen stdout/stderr des Subprozesses
        auf dieselbe Datei (O_APPEND, kein Verlust frueher Tracebacks).
        """
        self.job_dir.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(self.job_dir / LOG_FILENAME, encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S")
        )
        root = logging.getLogger()
        root.addHandler(handler)
        if root.level > logging.INFO or root.level == logging.NOTSET:
            root.setLevel(logging.INFO)

    @contextmanager
    def capture_source_log(self) -> Iterator[_SourceLogHandler]:
        """Sammelt die Log-Zeilen eines Quell-Laufs fuer status.json."""
        handler = _SourceLogHandler()
        root = logging.getLogger()
        root.addHandler(handler)
        try:
            yield handler
        finally:
            root.removeHandler(handler)
