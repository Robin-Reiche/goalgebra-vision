"""Refresh-Job (FR-47, AD-6): Quell-Laeufe, dann Snapshot-Build durchs DQ-Gate.

``run_refresh`` ist der Job-Prozess hinter ``squadvector-pipeline refresh``:
er pflegt status.json (JobRunner), nimmt das Single-Flight-Lock
``data/jobs/.lock``, laeuft die registrierten Quellen strikt sequenziell
mit Fehler-Isolation (eine ausgefallene Quelle stoppt nie den Lauf) und
baut danach den Snapshot durch das DQ-Gate mit Aktivierung. Abbruch ist
kooperativ (Cancel-Datei, Phasengrenzen); nach dem DQ-Entscheid ist Cancel
wirkungslos (Point of no Return).
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path

from squadvector_core.jobs import (
    LOG_FILENAME,
    SOURCE_FAILED,
    JobStatusError,
    JobsConfig,
    job_dir,
    list_job_ids,
    new_job_id,
    orphan_reason,
    pid_alive,
    read_status,
)

from ..jobs import PipelineLockError, pipeline_lock
from ..jobs.runner import JobCancelled, JobRunner
from .sources import RefreshContext, RefreshSource, build_refresh_registry

log = logging.getLogger("squadvector.refresh")


def _run_sources(
    runner: JobRunner,
    registry: dict[str, RefreshSource],
    names: list[str],
    data_dir: Path,
) -> set[str]:
    """Quell-Phase: sequenziell, Fehler-Isolation je Quelle (NFR-3),
    Cancel-Poll zwischen den Quellen. Liefert die fehlgeschlagenen Quellen."""
    failed: set[str] = set()
    ctx = RefreshContext(data_dir=data_dir)
    for name in names:
        runner.check_cancel("quellen")
        runner.source_started(name)
        log.info("Refresh: Quelle %s startet.", name)
        t0 = time.monotonic()
        outcome = None
        error: str | None = None
        with runner.capture_source_log() as capture:
            try:
                outcome = registry[name].refresh(ctx)
            except Exception as exc:  # noqa: BLE001 - Fehler-Isolation je Quelle
                error = f"{type(exc).__name__}: {exc}"
                log.warning("Refresh: Quelle %s fehlgeschlagen: %s", name, error)
        if outcome is None:
            runner.source_finished(
                name,
                status="fehler",
                message=error or "Unbekannter Fehler.",
                requests=0,
                duration_s=time.monotonic() - t0,
                protokoll=capture.lines,
            )
            failed.add(name)
            continue
        runner.source_finished(
            name,
            status=outcome.status,
            message=outcome.message,
            requests=outcome.requests,
            duration_s=outcome.duration_s,
            protokoll=capture.lines,
        )
        # Nur echte Fehler zaehlen als fehlgeschlagen: ein Budget-Stopp ist
        # ein eigener, definierter Quell-Status (kein source_failed-Flag).
        if outcome.status == SOURCE_FAILED:
            failed.add(name)
        log.info(
            "Refresh: Quelle %s beendet (Status %s, %d Request(s)).",
            name,
            outcome.status,
            outcome.requests,
        )
    return failed


def _stderr_targets(path: Path) -> bool:
    """True, wenn stderr bereits auf genau diese Datei zeigt (dev/inode)."""
    try:
        st_err = os.fstat(sys.stderr.fileno())
        st_log = os.stat(path)
    except (OSError, ValueError, AttributeError):
        return False
    return (st_err.st_dev, st_err.st_ino) == (st_log.st_dev, st_log.st_ino)


def run_refresh(
    data_dir: Path,
    jobs_config: JobsConfig,
    *,
    job_id: str | None = None,
    source_filter: str | None = None,
    registry: dict[str, RefreshSource] | None = None,
) -> int:
    """Fuehrt den Refresh-Job aus (CLI-Prozess = Job-Prozess, AD-6).

    Exit-Codes: 0 succeeded, 1 failed/cancelled, 2 Aufruf-Fehler.
    ``registry`` ist injizierbar (Registry-Vertrag, Dummy-Quellen-Test).
    """
    import duckdb

    from squadvector_core.schema import ManifestError

    from ..snapshot import SnapshotError
    from ..snapshot.build import build_snapshot

    registry = registry if registry is not None else build_refresh_registry()

    if job_id is None:
        job_id = new_job_id()
    try:
        job_dir(data_dir, job_id)  # validiert das ID-Muster (Pfad-Guard)
    except JobStatusError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    names = list(registry)
    unknown_source: str | None = None
    if source_filter is not None:
        if source_filter in registry:
            names = [source_filter]
        else:
            # Auch der Fehlfall ist ein Job: die API startet detacht und
            # validiert Quellen nicht (kein Pipeline-Import im Request-Pfad),
            # der failed-Status macht den Grund im Protokoll sichtbar.
            unknown_source = source_filter
            names = []

    runner = JobRunner(
        data_dir,
        job_id,
        job_type="refresh",
        source_names=names,
        heartbeat_seconds=jobs_config.heartbeat_seconds,
        pid=os.getpid(),
    )
    # Genau EIN Log-Kanal nach job.log: zeigt stderr schon auf die Datei
    # (detachter API-Start leitet stdout/stderr dorthin um), wuerde ein
    # zusaetzlicher FileHandler jede Zeile doppeln.
    if not _stderr_targets(runner.job_dir / LOG_FILENAME):
        runner.attach_log_file()
    runner.start()
    if unknown_source is not None:
        message = (
            f"Unbekannte Refresh-Quelle '{unknown_source}'. Registrierte "
            "Quellen: " + ", ".join(sorted(registry))
        )
        runner.finish_failed(message)
        print(message, file=sys.stderr)
        return 2
    log.info(
        "Refresh-Job %s gestartet (PID %d, Quellen: %s).",
        job_id,
        os.getpid(),
        ", ".join(names),
    )

    def phase_callback(phase: str, cancellable: bool) -> None:
        runner.set_phase(phase)
        log.info("Refresh: Phase %s.", phase)
        if cancellable:
            runner.check_cancel(phase)

    try:
        with pipeline_lock(data_dir, owner=f"job:{job_id}"):
            runner.set_running("quellen")
            failed = _run_sources(runner, registry, names, data_dir)
            if names and len(failed) == len(names):
                # Alle Quellen fehlgeschlagen: kein Build — ein Snapshot
                # aus unveraendertem Bestand waere ein leeres Versprechen.
                message = "Alle Quellen fehlgeschlagen, kein neuer Datenstand."
                runner.finish_failed(message)
                log.error("Refresh-Job %s: %s", job_id, message)
                print(message, file=sys.stderr)
                return 1
            # Refresh-Namen auf Coverage-Namen mappen (transfermarkt-register
            # erscheint in meta.coverage_levels als 'transfermarkt').
            failed_coverage: set[str] = set()
            for name in failed:
                failed_coverage.update(registry[name].coverage_sources or [name])
            result = build_snapshot(
                data_dir,
                phase_callback=phase_callback,
                failed_sources=failed_coverage,
                hold_lock=False,  # das Job-Lock ist bereits genommen
            )
    except PipelineLockError as exc:
        runner.finish_failed(str(exc))
        print(str(exc), file=sys.stderr)
        return 1
    except JobCancelled as exc:
        message = (
            f"{exc} Der Quell-Bestand bleibt erhalten, ein Staging-Rest "
            "wird vom naechsten Build-Start geraeumt."
        )
        runner.finish_cancelled(message)
        log.info("Refresh-Job %s abgebrochen: %s", job_id, message)
        print(message)
        return 1
    except (JobStatusError, SnapshotError, ManifestError, OSError, duckdb.Error) as exc:
        message = f"Refresh fehlgeschlagen: {exc}"
        runner.finish_failed(message)
        log.error("Refresh-Job %s: %s", job_id, message)
        print(message, file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - der Job-Endzustand ist der Kern
        # des Kontrakts (AD-6): auch ein unerwarteter Fehler darf nie ein
        # eingefrorenes running/queued in status.json hinterlassen.
        message = f"Refresh unerwartet fehlgeschlagen ({type(exc).__name__}): {exc}"
        runner.finish_failed(message)
        log.exception("Refresh-Job %s: %s", job_id, message)
        print(message, file=sys.stderr)
        return 1

    # Erwartungs-Anker (Story 2.6): der Refresh baut immer regulaer — der
    # kuratierte Demo-Zustand lebt nur in der markierten Beispiel-Version.
    log.info(
        "Refresh: der aktivierte Snapshot %s ist ein Regulaer-Build ohne "
        "Beispiel-Fixierung; die markierte Beispiel-Version (example.json) "
        "bleibt unberuehrt.",
        result.snapshot_id,
    )
    message = f"Refresh abgeschlossen: Snapshot {result.snapshot_id} gebaut und aktiviert."
    if failed:
        message += (
            f" Fehlgeschlagene Quelle(n): {', '.join(sorted(failed))} "
            "(in der Coverage als source_failed gekennzeichnet)."
        )
    runner.finish_succeeded(message)
    log.info("Refresh-Job %s: %s", job_id, message)
    print(message)
    return 0


def cleanup_jobs(
    data_dir: Path, *, keep_last: int, orphan_after_seconds: float = 30.0
) -> tuple[list[str], int]:
    """Raeumt alte Job-Verzeichnisse: die letzten ``keep_last`` bleiben.

    Aktive Jobs (nicht-terminal und nicht verwaist) werden nie geraeumt;
    lebt die PID eines nicht-terminalen Jobs noch, bleibt das Verzeichnis
    auch bei stale Heartbeat (ein haengender Prozess koennte wieder
    schreiben). Aufraeumen passiert nur ueber diesen expliziten CLI-Befehl
    (AD-6). Liefert (geraeumte IDs, verbleibende Anzahl); ein nicht
    raeumbares Verzeichnis ist ein JobStatusError (deutsche Meldung).
    """
    import shutil

    ids = list_job_ids(data_dir)  # neueste zuerst
    removed: list[str] = []
    for job_id in ids[keep_last:]:
        directory = job_dir(data_dir, job_id)
        try:
            status = read_status(directory)
        except JobStatusError:
            # Verzeichnis ohne lesbaren Status jenseits des Fensters: Rest
            # eines kaputten Laufs, darf weg.
            status = None
        if status is not None and status.state in ("queued", "running"):
            alive = status.pid is not None and pid_alive(status.pid)
            if alive or orphan_reason(status, orphan_after_seconds=orphan_after_seconds) is None:
                log.info("jobs-cleanup: Job %s laeuft noch, bleibt.", job_id)
                continue
        try:
            shutil.rmtree(directory)
        except OSError as exc:
            raise JobStatusError(
                f"jobs-cleanup: Job-Verzeichnis {directory} laesst sich nicht "
                f"raeumen: {exc}"
            ) from exc
        removed.append(job_id)
    return removed, len(ids) - len(removed)
