"""Lizenz-Allowlist fuer CV-Modell-Artefakte (Story 8.2, AC-1, NFR-7).

Eigene Datei statt eines Blocks in ``domain.yaml``: die ist per AR-13 die
Quelle fuer Taxonomien und Schwellen, Lizenzen sind weder das eine noch das
andere. Der Manifest-Schreiber prueft jedes referenzierte Modell-Artefakt
gegen diese Liste; ein Artefakt ohne Lizenz-Referenz bricht den Lauf ab.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from squadvector_core.config import get_configs_dir

LIZENZEN_FILENAME = "modell-lizenzen.yaml"


class LizenzError(ValueError):
    """Lizenz fehlt, ist verboten oder steht nicht in der Allowlist."""


@dataclass(frozen=True)
class LizenzAllowlist:
    """Inhalt von configs/modell-lizenzen.yaml."""

    erlaubt: tuple[str, ...]
    verboten: dict[str, str] = field(default_factory=dict)

    def pruefe(self, spdx: str) -> None:
        """Wirft LizenzError mit deutschem Klartext, wenn die Lizenz nicht traegt."""
        kennung = spdx.strip() if isinstance(spdx, str) else ""
        if not kennung:
            raise LizenzError(
                "Modell-Artefakt ohne Lizenz-Referenz: jedes im Manifest "
                "referenzierte Artefakt braucht eine SPDX-Kennung "
                f"aus configs/{LIZENZEN_FILENAME} (AC-1, NFR-7)."
            )
        if kennung in self.verboten:
            raise LizenzError(
                f"Lizenz '{kennung}' steht auf der Verbotsliste in "
                f"configs/{LIZENZEN_FILENAME}: {self.verboten[kennung]}"
            )
        if kennung not in self.erlaubt:
            raise LizenzError(
                f"Lizenz '{kennung}' steht nicht in der Allowlist "
                f"configs/{LIZENZEN_FILENAME} (erlaubt: {', '.join(self.erlaubt)}). "
                "Eine ungepruefte Lizenz darf nicht ins Manifest."
            )


def _eintraege(data: Any, name: str, path: Path) -> list[dict]:
    if not isinstance(data, dict) or name not in data:
        raise LizenzError(f"{path}: Abschnitt '{name}' fehlt.")
    section = data[name]
    if not isinstance(section, list) or not section:
        raise LizenzError(f"{path}: '{name}' muss eine nicht-leere Liste sein.")
    for eintrag in section:
        if not isinstance(eintrag, dict) or not str(eintrag.get("spdx", "")).strip():
            raise LizenzError(
                f"{path}: jeder Eintrag unter '{name}' braucht eine "
                "nicht-leere SPDX-Kennung."
            )
    return section


def load_lizenz_allowlist() -> LizenzAllowlist:
    """Laedt die Allowlist; jeder fehlende Abschnitt ist ein harter Fehler."""
    path = get_configs_dir() / LIZENZEN_FILENAME
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LizenzError(
            f"configs/{LIZENZEN_FILENAME} fehlt oder ist nicht lesbar ({path}): {exc}"
        ) from exc
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise LizenzError(f"{path} ist kein gueltiges YAML: {exc}") from exc

    erlaubt = tuple(
        str(e["spdx"]).strip() for e in _eintraege(data, "erlaubt", path)
    )
    verboten = {}
    for eintrag in _eintraege(data, "verboten", path):
        grund = str(eintrag.get("grund", "")).strip()
        if not grund:
            raise LizenzError(
                f"{path}: verbotene Lizenz '{eintrag['spdx']}' braucht einen "
                "Klartext-Grund, sonst steht in der Fehlermeldung nichts."
            )
        verboten[str(eintrag["spdx"]).strip()] = grund
    doppelt = sorted(set(erlaubt) & set(verboten))
    if doppelt:
        raise LizenzError(
            f"{path}: {', '.join(doppelt)} steht zugleich unter 'erlaubt' und "
            "'verboten'."
        )
    return LizenzAllowlist(erlaubt=erlaubt, verboten=verboten)


def pruefe_lizenz(spdx: str) -> None:
    """Prueft eine einzelne SPDX-Kennung gegen die Allowlist auf der Platte."""
    load_lizenz_allowlist().pruefe(spdx)
