"""Einmaliger Sweep ueber den Sofascore-Rohbestand (Story 10.1, Art. 9 DSGVO).

Der Strip im Quell-Client entfernt die konfigurierten Felder
(``cache.strip_fields``) beim Cache-Write und holt es beim Cache-Read fuer
Alt-Dateien nach. Das reicht fuer ein Art.-9-Argument nicht: eine Datei, die
nie wieder gelesen wird, behielte ihre Gesundheitsdaten fuer immer. Der Sweep
geht deshalb ueber ALLE vorhandenen Dateien, nicht nur ueber die, die zufaellig
noch jemand anfasst.

Er ist netzfrei, idempotent und laeuft als eigenes CLI-Subkommando
(``squadvector-pipeline cache-sweep``) sowie automatisch zu Beginn jedes
Backfills — bevor der erste Request rausgeht.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .match_stats import endpunkt_name, read_cache, strip_felder, write_cache

log = logging.getLogger("squadvector.snapshot")

QUELLE = "sofascore"


def sweep_cache(data_dir: Path, strip_fields: dict[str, list[str]]) -> dict[str, int]:
    """Wendet cache.strip_fields auf alle Dateien in data/raw/sofascore/ an.

    Liefert die Bilanz (geprueft, bereinigt, entfernte Felder, unlesbar).
    Unlesbare Dateien werden gezaehlt und uebersprungen: der naechste Abruf
    holt sie ohnehin neu.
    """
    bilanz = {"geprueft": 0, "bereinigt": 0, "felder": 0, "unlesbar": 0}
    raw = data_dir / "raw" / QUELLE
    if not raw.is_dir():
        return bilanz
    felder_je_endpunkt = {
        str(endpunkt): frozenset(str(f) for f in felder)
        for endpunkt, felder in (strip_fields or {}).items()
        if felder
    }
    if not felder_je_endpunkt:
        return bilanz
    for path in sorted(raw.glob("*.json")):
        felder = felder_je_endpunkt.get(endpunkt_name(path.name))
        if not felder:
            continue
        bilanz["geprueft"] += 1
        payload: Any = read_cache(path)
        if payload is None:
            bilanz["unlesbar"] += 1
            continue
        bereinigt, entfernt = strip_felder(payload, felder)
        if not entfernt:
            continue
        write_cache(path, bereinigt)
        bilanz["bereinigt"] += 1
        bilanz["felder"] += entfernt
        log.info(
            "Cache-Sweep: %d Feld(er) aus %s entfernt (%s).",
            entfernt,
            path.name,
            ", ".join(sorted(felder)),
        )
    return bilanz
