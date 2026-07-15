"""Deterministische Spieler-ID-Bruecke (Story 10.2).

Anders als die Spiel-Zuordnung aus Story 10.1 (die fuzzy sein MUSS, weil es
keine gemeinsame ID gibt) hat der Spieler zwei harte Schluessel, deshalb ist
diese Bruecke rein deterministisch, kein Fuzzy-Fallback:

- Weg 1 (reep): die reep-Ressource bildet die Sofascore-Spieler-ID auf das
  kanonische Register ab (``key_sofascore`` -> ``key_transfermarkt``,
  persistiert in ``core.source_map_player`` mit Quelle sofascore).
- Weg 2 (Trikotnummer): der Join ``(game_id, heim, nummer)`` gegen
  ``stats.game_lineup`` — Transfermarkt liefert die Nummer spieltagsgenau.

Aufloesung: Uebereinstimmung oder genau ein Weg liefert einen Treffer, die
Zeile vermerkt den Weg. Widersprechen sich die Wege oder ist eine Nummer in
derselben Aufstellung doppelt, geht der Fall als unsicherer Kandidat in die
Pruef-Queue und die Statistik-Zeile bleibt unmatched (nie eine stille
Aufloesung, AR-6). Ein Spieler ohne ``key_sofascore`` und ohne verwertbare
Nummer bleibt unmatched, seine Zeile wird verworfen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

WEG_REEP = "reep_key"
WEG_NUMMER = "trikotnummer"
WEG_BEIDE = "reep+trikotnummer"

GRUND_WIDERSPRUCH = "widerspruch"
GRUND_DOPPELNUMMER = "doppelnummer"


@dataclass(frozen=True)
class Kandidat:
    """Ein Sofascore-Aufstellungsspieler vor der Bruecke."""

    sofascore_pid: str
    heim: bool | None
    nummer: int | None


@dataclass(frozen=True)
class Treffer:
    """Ein aufgeloester Spieler: kanonische ID plus Weg-Vermerk."""

    canonical_id: int
    weg: str


@dataclass(frozen=True)
class QueueFall:
    """Ein unsicherer Kandidat fuer die Pruef-Queue (unmatched bis Entscheid)."""

    sofascore_pid: str
    grund: str  # widerspruch | doppelnummer
    reep_kandidat: int | None
    nummer_kandidat: int | None


@dataclass
class BrueckenBilanz:
    """Ergebnis der Bruecke fuer eine Aufstellung."""

    treffer: dict[str, Treffer] = field(default_factory=dict)
    queue: list[QueueFall] = field(default_factory=list)
    verworfen: list[str] = field(default_factory=list)  # kein Schluessel

    def zaehlung(self) -> dict[str, int]:
        wege = {WEG_REEP: 0, WEG_NUMMER: 0, WEG_BEIDE: 0}
        for treffer in self.treffer.values():
            wege[treffer.weg] = wege.get(treffer.weg, 0) + 1
        return {
            "gemappt": len(self.treffer),
            "queue": len(self.queue),
            "verworfen": len(self.verworfen),
            **{f"weg_{k}": v for k, v in wege.items()},
        }


def bruecke_aufstellung(
    kandidaten: list[Kandidat],
    *,
    reep_map: Mapping[str, int],
    nummer_map: Mapping[tuple[bool, int], int],
    tm_doppelnummern: set[tuple[bool, int]],
) -> BrueckenBilanz:
    """Loest eine ganze Aufstellung deterministisch auf.

    ``reep_map``: Sofascore-Spieler-ID -> kanonische player_id (Weg 1).
    ``nummer_map``: (heim, nummer) -> kanonische player_id aus stats.game_lineup
    (Weg 2). ``tm_doppelnummern``: (heim, nummer)-Paare, die im TM-Lineup
    mehrfach vorkommen — die Nummer ist dort kein eindeutiger Schluessel. Eine
    Nummer, die schon INNERHALB der Sofascore-Aufstellung doppelt vergeben ist,
    wird zusaetzlich erkannt. In beiden Faellen geht die Zeile in die Queue
    (I/O-Matrix: beide unmatched).
    """
    zaehler: dict[tuple[bool, int], int] = {}
    for kandidat in kandidaten:
        if kandidat.heim is not None and kandidat.nummer is not None:
            schluessel = (kandidat.heim, kandidat.nummer)
            zaehler[schluessel] = zaehler.get(schluessel, 0) + 1
    doppelt = {s for s, n in zaehler.items() if n > 1} | set(tm_doppelnummern)

    bilanz = BrueckenBilanz()
    for kandidat in kandidaten:
        weg1 = reep_map.get(kandidat.sofascore_pid)
        nummer_schluessel: tuple[bool, int] | None = None
        if kandidat.heim is not None and kandidat.nummer is not None:
            nummer_schluessel = (kandidat.heim, kandidat.nummer)
        # Doppelnummer: die Nummer ist kein Schluessel mehr, der Fall gehoert
        # vor einen Menschen (nie stille Aufloesung, auch nicht ueber reep).
        if nummer_schluessel is not None and nummer_schluessel in doppelt:
            bilanz.queue.append(
                QueueFall(
                    kandidat.sofascore_pid,
                    GRUND_DOPPELNUMMER,
                    weg1,
                    None,
                )
            )
            continue
        weg2 = nummer_map.get(nummer_schluessel) if nummer_schluessel else None
        if weg1 is not None and weg2 is not None:
            if weg1 == weg2:
                bilanz.treffer[kandidat.sofascore_pid] = Treffer(weg1, WEG_BEIDE)
            else:
                bilanz.queue.append(
                    QueueFall(
                        kandidat.sofascore_pid, GRUND_WIDERSPRUCH, weg1, weg2
                    )
                )
        elif weg1 is not None:
            bilanz.treffer[kandidat.sofascore_pid] = Treffer(weg1, WEG_REEP)
        elif weg2 is not None:
            bilanz.treffer[kandidat.sofascore_pid] = Treffer(weg2, WEG_NUMMER)
        else:
            bilanz.verworfen.append(kandidat.sofascore_pid)
    return bilanz
