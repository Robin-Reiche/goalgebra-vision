"""Config-Loader-Stub: loest DATA_DIR auf.

data/ liegt via DATA_DIR auf ext4 im WSL-Home, nie unter /mnt/*.
Die /mnt-Invariante wird hier beim Aufloesen erzwungen, scripts/dev.sh
prueft sie zusaetzlich vor dem Prozessstart.
"""

import os
from pathlib import Path


def get_data_dir() -> Path:
    """Liefert das Datenverzeichnis aus DATA_DIR, Default $HOME/squadvector-data.

    Wirft ValueError, wenn der aufgeloeste Pfad unter /mnt/ liegt.
    """
    raw = os.environ.get("DATA_DIR", "").strip()
    if raw:
        path = Path(raw).expanduser()
    else:
        path = Path.home() / "squadvector-data"
    resolved = path.resolve()
    if resolved.is_relative_to("/mnt"):
        raise ValueError(
            f"DATA_DIR ({resolved}) liegt unter /mnt/. Das Datenverzeichnis muss "
            "auf ext4 im WSL-Home liegen, das 9p-Dateisystem unter /mnt/ bricht "
            "SQLite-Locking."
        )
    return resolved


def get_configs_dir() -> Path:
    """Liefert das versionierte configs/-Verzeichnis des Repos.

    Aufloesung: CONFIGS_DIR aus der Umgebung (fuer Tests), sonst relativ zum
    installierten core-Package (uv-Workspace, editable Install im Repo).
    """
    raw = os.environ.get("CONFIGS_DIR", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    # core/src/squadvector_core/config.py -> Repo-Root ist parents[3]
    return Path(__file__).resolve().parents[3] / "configs"
