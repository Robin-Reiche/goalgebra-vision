"""Spielstatus-Kontrakt (AR-8): Status-Enum, Minuten-Tupel, Quell-Status-Mapping.

Eigentum des core-Packages: Pipeline (Ingest) und API nutzen Enum und
Ableitung nur, keine eigene Statuslogik. Datenstand-first (Epic 2):
``beendet`` nur bei vorliegendem Endstand (inklusive Verlaengerung und
Elfmeterschiessen), ``live`` nur bei ingestierten In-Spiel-Daten ohne
End-/Sonderstatus, sonst ``anstehend`` — auch wenn der Anpfiff vor dem
Snapshot-Stichtag liegt. Sonderausgaenge (Abbruch, Annullierung,
Verlegung) sind nie live. Die Spielminute ist ein Tupel (Periode, Minute,
Zusatzminute); NULL heisst unbekannt, nie 0.
"""

from __future__ import annotations

import re

STATUS_ANSTEHEND = "anstehend"
STATUS_LIVE = "live"
STATUS_BEENDET = "beendet"
GAME_STATUSES = (STATUS_ANSTEHEND, STATUS_LIVE, STATUS_BEENDET)

# ESPN-Quell-Status (status.type.name der Schedule-JSONs, Katalog Epic 1).
# End-Status: das Spiel ist regulaer zu Ende, inklusive Verlaengerung und
# Elfmeterschiessen — beendet wird es datenstand-first trotzdem nur mit
# tatsaechlich vorliegendem Endstand.
ESPN_END_STATUSES = frozenset(
    {
        "STATUS_FULL_TIME",
        "STATUS_FINAL",
        "STATUS_FINAL_AET",
        "STATUS_FINAL_PEN",
    }
)

# Sonderausgaenge (Abbruch, Annullierung, Verlegung, Wertung): nie live,
# und ohne Endstand auch nie beendet.
ESPN_SPECIAL_STATUSES = frozenset(
    {
        "STATUS_POSTPONED",
        "STATUS_CANCELED",
        "STATUS_CANCELLED",
        "STATUS_ABANDONED",
        "STATUS_SUSPENDED",
        "STATUS_DELAYED",
        "STATUS_RESCHEDULED",
        "STATUS_FORFEIT",
    }
)


def is_espn_special_status(name: str | None) -> bool:
    """Sonderausgang laut ESPN-Quell-Status (nie live)."""
    return name is not None and name.strip().upper() in ESPN_SPECIAL_STATUSES


def is_espn_end_status(name: str | None, completed: bool | None) -> bool:
    """Regulaeres Spielende laut ESPN-Quell-Status.

    ``completed`` faengt End-Varianten ausserhalb der bekannten Namensliste
    ab; Sonderausgaenge zaehlen nie als regulaeres Ende, auch wenn die
    Quelle sie als completed markiert (Wertung/Abbruch).
    """
    if is_espn_special_status(name):
        return False
    if name is not None and name.strip().upper() in ESPN_END_STATUSES:
        return True
    return bool(completed)


def derive_game_status(
    *, endstand: bool, in_spiel_daten: bool, sonderstatus: bool
) -> str:
    """Datenstand-first Status-Ableitung (AR-8, einzige Statuslogik).

    Reihenfolge bindend: ein vorliegender Endstand heisst beendet; ein
    Sonderausgang ist nie live; In-Spiel-Daten ohne End-/Sonderstatus
    heissen live; alles andere (auch Anpfiff vor dem Stichtag ohne Daten)
    bleibt anstehend.
    """
    if endstand:
        return STATUS_BEENDET
    if sonderstatus:
        return STATUS_ANSTEHEND
    if in_spiel_daten:
        return STATUS_LIVE
    return STATUS_ANSTEHEND


# ESPN displayClock: "72'", "45'+2'", "90'+14'" — mit Toleranz fuer
# Leerraum. Alles andere (z. B. "HT", leer) ist unbekannt, nie 0.
_DISPLAY_CLOCK_PATTERN = re.compile(r"^\s*(\d{1,3})'\s*(?:\+\s*(\d{1,3})'\s*)?$")


def parse_display_clock(text: str | None) -> tuple[int | None, int | None]:
    """(Minute, Zusatzminute) aus ESPN ``displayClock``.

    "90'+14'" liefert (90, 14), "72'" liefert (72, None); unparsebare
    Werte liefern (None, None) — NULL heisst unbekannt, nie 0.
    """
    if text is None:
        return (None, None)
    match = _DISPLAY_CLOCK_PATTERN.match(str(text))
    if match is None:
        return (None, None)
    minute = int(match.group(1))
    added = int(match.group(2)) if match.group(2) is not None else None
    return (minute, added)
