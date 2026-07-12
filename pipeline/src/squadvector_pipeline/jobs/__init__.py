"""Job-Infrastruktur der Pipeline (AD-6): Single-Flight-Lock und Job-Rahmen.

Das OS-Lockfile ``data/jobs/.lock`` loest das 1.4-Build-Lock
(``snapshots/.build.lock``) ab: hoechstens ein Pipeline-Lauf gleichzeitig,
genommen von API-Trigger UND manuellen CLI-Laeufen (build, refresh,
seed-import, mark-example). Der Lock-Inhalt nennt den aktuellen Besitzer
(Job-ID oder CLI-Kommando) fuer die 409-Meldung der API.
"""

from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from squadvector_core.jobs import JOB_LOCK_FILENAME, LOCK_OWNER_FILENAME, jobs_dir


class PipelineLockError(Exception):
    """Lock belegt: definierte Ablehnung mit deutscher Meldung und Besitzer."""

    def __init__(self, lock_path: Path, owner: str | None) -> None:
        self.owner = owner or None
        wer = f" (aktiv: {owner})" if owner else ""
        super().__init__(
            f"Ein anderer Pipeline-Lauf ist aktiv{wer} (Lock {lock_path}). "
            "Bitte warten, bis er beendet ist."
        )


def lock_path(data_dir: Path) -> Path:
    return jobs_dir(data_dir) / JOB_LOCK_FILENAME


def read_lock_owner(data_dir: Path) -> str | None:
    """Besitzer-Kennung aus dem Lock-Inhalt (nur aussagekraeftig, solange
    das flock gehalten wird — der Inhalt bleibt nach Freigabe stehen)."""
    try:
        text = lock_path(data_dir).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def _write_owner_file(root: Path, owner: str) -> None:
    """Atomare Owner-Datei fuer die flock-freie Probe (core.jobs)."""
    tmp = root / f"{LOCK_OWNER_FILENAME}.tmp-{os.getpid()}"
    tmp.write_text(
        json.dumps({"owner": owner, "pid": os.getpid()}, ensure_ascii=False),
        encoding="utf-8",
    )
    os.replace(tmp, root / LOCK_OWNER_FILENAME)


@contextmanager
def pipeline_lock(data_dir: Path, owner: str) -> Iterator[None]:
    """Exklusives, nicht blockierendes Prozess-Lock (Single-Flight, AD-6).

    Ist das Lock belegt, verweigert der Lauf mit PipelineLockError
    (deutsche Meldung inklusive Besitzer). Das flock haengt am fd und wird
    beim Schliessen freigegeben; der Inhalt (Besitzer) wird beim Nehmen
    ueberschrieben. Zusaetzlich schreibt der Halter die Owner-Datei
    ``.lock.owner`` (Besitzer plus PID, atomar) und loescht sie beim
    Freigeben: die Probe der API liest nur diese Datei — bleibt sie nach
    einem Crash liegen, entwertet die tote PID sie (gilt als frei).
    """
    root = jobs_dir(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / JOB_LOCK_FILENAME
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise PipelineLockError(path, read_lock_owner(data_dir)) from exc
        os.ftruncate(fd, 0)
        os.write(fd, owner.encode("utf-8"))
        _write_owner_file(root, owner)
        try:
            yield
        finally:
            try:
                (root / LOCK_OWNER_FILENAME).unlink(missing_ok=True)
            except OSError:
                pass  # Rest wird durch die tote PID entwertet
    finally:
        os.close(fd)  # gibt das flock frei
