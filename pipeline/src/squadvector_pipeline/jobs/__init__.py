"""Job-Infrastruktur der Pipeline (AD-6): Single-Flight-Lock und Job-Rahmen.

Zwei getrennte Lock-Domaenen (AR-10), je ein OS-Lockfile unter
``data/jobs/``:

* ``.snapshot.lock`` — Forecast-Strang: hoechstens ein Pipeline-Lauf
  gleichzeitig, genommen von API-Trigger UND manuellen CLI-Laeufen (build,
  refresh, seed-import, mark-example). Loest das 1.4-Build-Lock
  (``snapshots/.build.lock``) ab.
* ``.vision.lock`` — Vision-Strang (Epic 8): ein Vision-Lauf blockiert
  keinen Forecast-Refresh und umgekehrt.

Der Lock-Inhalt nennt den aktuellen Besitzer (Job-ID oder CLI-Kommando)
fuer die 409-Meldung der API.
"""

from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from squadvector_core.jobs import (
    LEGACY_LOCK_FILENAMES,
    LOCK_DOMAIN_SNAPSHOT,
    jobs_dir,
    lock_filename,
    lock_owner_filename,
)


class PipelineLockError(Exception):
    """Lock belegt: definierte Ablehnung mit deutscher Meldung und Besitzer."""

    def __init__(self, lock_path: Path, owner: str | None) -> None:
        self.owner = owner or None
        wer = f" (aktiv: {owner})" if owner else ""
        super().__init__(
            f"Ein anderer Pipeline-Lauf ist aktiv{wer} (Lock {lock_path}). "
            "Bitte warten, bis er beendet ist."
        )


def lock_path(data_dir: Path, *, domain: str = LOCK_DOMAIN_SNAPSHOT) -> Path:
    return jobs_dir(data_dir) / lock_filename(domain)


def read_lock_owner(data_dir: Path, *, domain: str = LOCK_DOMAIN_SNAPSHOT) -> str | None:
    """Besitzer-Kennung aus dem Lock-Inhalt (nur aussagekraeftig, solange
    das flock gehalten wird — der Inhalt bleibt nach Freigabe stehen)."""
    try:
        text = lock_path(data_dir, domain=domain).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text or None


def _write_owner_file(root: Path, owner: str, domain: str) -> None:
    """Atomare Owner-Datei fuer die flock-freie Probe (core.jobs)."""
    name = lock_owner_filename(domain)
    tmp = root / f"{name}.tmp-{os.getpid()}"
    tmp.write_text(
        json.dumps({"owner": owner, "pid": os.getpid()}, ensure_ascii=False),
        encoding="utf-8",
    )
    os.replace(tmp, root / name)


def _drop_legacy_locks(root: Path) -> None:
    """Raeumt die Reste der frueheren globalen ``.lock``-Konvention weg.

    Nach der Domaenen-Trennung liest die Alt-Dateien niemand mehr; ohne
    dieses Aufraeumen blieben sie als tote Reste im Datenverzeichnis liegen.
    """
    for name in LEGACY_LOCK_FILENAMES:
        try:
            (root / name).unlink(missing_ok=True)
        except OSError:
            pass  # ein Rest ist harmlos, der naechste Lauf versucht es erneut


@contextmanager
def pipeline_lock(
    data_dir: Path, owner: str, *, domain: str = LOCK_DOMAIN_SNAPSHOT
) -> Iterator[None]:
    """Exklusives, nicht blockierendes Prozess-Lock (Single-Flight, AD-6).

    Ist das Lock belegt, verweigert der Lauf mit PipelineLockError
    (deutsche Meldung inklusive Besitzer). Das flock haengt am fd und wird
    beim Schliessen freigegeben; der Inhalt (Besitzer) wird beim Nehmen
    ueberschrieben. Zusaetzlich schreibt der Halter die Owner-Datei
    ``<domain>.lock.owner`` (Besitzer plus PID, atomar) und loescht sie beim
    Freigeben: die Probe der API liest nur diese Datei — bleibt sie nach
    einem Crash liegen, entwertet die tote PID sie (gilt als frei).

    ``domain`` waehlt die Lock-Domaene: 'snapshot' (Forecast, Default) oder
    'vision'. Die beiden verdraengen sich nie gegenseitig (AR-10).
    """
    root = jobs_dir(data_dir)
    root.mkdir(parents=True, exist_ok=True)
    path = root / lock_filename(domain)
    _drop_legacy_locks(root)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise PipelineLockError(path, read_lock_owner(data_dir, domain=domain)) from exc
        os.ftruncate(fd, 0)
        os.write(fd, owner.encode("utf-8"))
        _write_owner_file(root, owner, domain)
        try:
            yield
        finally:
            try:
                (root / lock_owner_filename(domain)).unlink(missing_ok=True)
            except OSError:
                pass  # Rest wird durch die tote PID entwertet
    finally:
        os.close(fd)  # gibt das flock frei
