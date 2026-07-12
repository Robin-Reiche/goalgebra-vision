"""Beispiel-Fixierung (Story 2.6): kuratierte Spiele auf live/anstehend fixieren.

Eigene Build-Phase, die NUR bei ``squadvector-pipeline build --beispiel``
laeuft — nach den Panel-Phasen (Lineups), vor dem DQ-Gate. Sie stellt in
der Staging-DB den Zustand her, den ein Refresh zum Stichtag mitten im
Spieltag ingestiert haette (datenstand-first, AR-8), ohne den Raw-Cache je
zu mutieren:

- live: Status live plus Minuten-Tupel; Events und Momentum-Punkte nach
  der fixierten Minute werden entfernt (flache Minuten, Periode/Minute-
  Semantik), der Spielstand wird als Zwischenstand aus den verbleibenden
  Tor-Events abgeleitet (nie der Endstand), End-Statistiken (match_stats)
  entfernt — der live-Absence-Text greift. Aufstellungen bleiben (live
  zeigt reale Aufstellungen, Story 2.5).
- anstehend: Status anstehend, Tore NULL, Minuten-Tupel NULL; Events,
  Statistiken, Momentum und Aufstellungen (inkl. Formationen) werden
  entfernt — die typisierten Absencen (no_prediction) greifen.

Die Config ``configs/beispiel_fixierung.yaml`` wird hart validiert
(deutsche Meldung, Abbruch VOR dem Build). Eine anstehend-game_id ohne
Bestand ist nur eine Warnung (Spiel wird uebersprungen, der Build laeuft
durch); scheitert dagegen die live-Fixierung (unbekannte game_id oder
keine Events bis zur fixierten Minute), bricht der Build ab — ein
--beispiel-Build ohne Belegfall waere ein regulaer wirkender Snapshot.
Das Manifest weist die Fixierung unter ``beispiel_fixierung`` aus
(game_ids samt Ziel-Status).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import duckdb
import yaml

from squadvector_core.game_status import STATUS_ANSTEHEND, STATUS_LIVE

from . import SnapshotError
from .game_events import MAX_MINUTE

log = logging.getLogger("squadvector.snapshot")

BEISPIEL_CONFIG_FILENAME = "beispiel_fixierung.yaml"

# Flache Minuten-Konvention der Event-Tabellen (Story 2.4): Periode 1
# traegt Minute 1..45, Periode 2 Minute 46..90, Nachspielzeit als added.
_PERIODEN_MINUTEN = {1: (1, 45), 2: (46, 90)}


def _fail(message: str) -> SnapshotError:
    return SnapshotError(f"configs/{BEISPIEL_CONFIG_FILENAME}: {message}")


def _require_game_id(value: Any, *, context: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise _fail(f"{context}: 'game_id' muss eine positive Ganzzahl sein.")
    return value


def _validate_minute(raw: Any) -> dict[str, int | None]:
    """Minuten-Tupel (Periode, Minute, Zusatzminute) hart validieren."""
    if not isinstance(raw, dict):
        raise _fail("live.minute: erwartet ein Mapping mit period und minute.")
    unknown = sorted(str(k) for k in raw if k not in {"period", "minute", "added"})
    if unknown:
        raise _fail(
            f"live.minute: unbekannte(r) Schluessel: {', '.join(unknown)}. "
            "Erlaubt sind: period, minute, added."
        )
    period = raw.get("period")
    # bool explizit ablehnen: True == 1 wuerde sonst als Periode 1 durchgehen.
    if isinstance(period, bool) or period not in _PERIODEN_MINUTEN:
        raise _fail("live.minute.period muss 1 oder 2 sein (Halbzeiten).")
    minute = raw.get("minute")
    lo, hi = _PERIODEN_MINUTEN[period]
    if (
        not isinstance(minute, int)
        or isinstance(minute, bool)
        or not lo <= minute <= hi
    ):
        raise _fail(
            f"live.minute.minute muss in Periode {period} zwischen {lo} und "
            f"{hi} liegen (flache Minuten, Nachspielzeit als added)."
        )
    # Mehrdeutigkeits-Zone: die flache Minuten-Achse (Momentum) kann die
    # 1.-HZ-Nachspielzeit (45+1..45+4 -> flach 46..49) nicht von der fruehen
    # 2. Halbzeit unterscheiden — eine Kappung dort waere nicht eindeutig.
    if period == 2 and minute < 50:
        raise _fail(
            "live.minute.minute: Periode 2 ist erst ab Minute 50 fixierbar "
            "(die flache Achse unterscheidet 46-49 nicht von der "
            "1.-HZ-Nachspielzeit)."
        )
    added = raw.get("added")
    if added is not None and (
        not isinstance(added, int) or isinstance(added, bool) or added < 1
    ):
        raise _fail("live.minute.added muss fehlen oder eine Ganzzahl >= 1 sein.")
    if added is not None and minute != hi:
        raise _fail(
            f"live.minute.added ist nur am Periodenende (Minute {hi}) plausibel."
        )
    if added is not None and minute + added > MAX_MINUTE:
        raise _fail(
            f"live.minute: minute + added ({minute + added}) liegt ueber "
            f"{MAX_MINUTE} (MAX_MINUTE der Pipeline)."
        )
    return {"period": period, "minute": minute, "added": added}


def load_beispiel_config(path: Path) -> dict[str, Any]:
    """Laedt und validiert die Fixierungs-Config (hart, deutsche Meldungen).

    Ergebnis: {"live": {"game_id": int, "minute": {...}},
    "anstehend": [game_id, ...]} — genau ein live-Spiel mit Minuten-Tupel,
    mindestens ein anstehend-Spiel.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SnapshotError(
            f"configs/{BEISPIEL_CONFIG_FILENAME} fehlt oder ist nicht lesbar "
            f"({path}): {exc}"
        ) from exc
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise _fail(f"kein gueltiges YAML: {exc}")
    if not isinstance(data, dict):
        raise _fail("erwartet ein Mapping mit den Abschnitten live und anstehend.")
    unknown = sorted(str(k) for k in data if k not in {"live", "anstehend"})
    if unknown:
        raise _fail(
            f"unbekannte(r) Abschnitt(e): {', '.join(unknown)}. "
            "Erlaubt sind: live, anstehend."
        )

    live = data.get("live")
    if not isinstance(live, dict):
        raise _fail("Abschnitt 'live' fehlt oder ist kein Mapping (genau ein Spiel).")
    unknown = sorted(str(k) for k in live if k not in {"game_id", "minute"})
    if unknown:
        raise _fail(
            f"live: unbekannte(r) Schluessel: {', '.join(unknown)}. "
            "Erlaubt sind: game_id, minute."
        )
    live_id = _require_game_id(live.get("game_id"), context="live")
    minute = _validate_minute(live.get("minute"))

    anstehend_raw = data.get("anstehend")
    if not isinstance(anstehend_raw, list) or not anstehend_raw:
        raise _fail(
            "Abschnitt 'anstehend' muss eine nicht-leere Liste sein "
            "(mindestens ein Spiel)."
        )
    anstehend: list[int] = []
    for index, entry in enumerate(anstehend_raw):
        context = f"anstehend[{index}]"
        if not isinstance(entry, dict):
            raise _fail(f"{context}: erwartet ein Mapping mit game_id.")
        unknown = sorted(str(k) for k in entry if k != "game_id")
        if unknown:
            raise _fail(
                f"{context}: unbekannte(r) Schluessel: {', '.join(unknown)}. "
                "Erlaubt ist: game_id."
            )
        anstehend.append(_require_game_id(entry.get("game_id"), context=context))
    if len(set(anstehend)) != len(anstehend):
        raise _fail("anstehend: doppelte game_ids.")
    if live_id in anstehend:
        raise _fail(
            f"game_id {live_id} ist gleichzeitig live und anstehend konfiguriert."
        )
    return {"live": {"game_id": live_id, "minute": minute}, "anstehend": anstehend}


def _game_exists(con: duckdb.DuckDBPyConnection, game_id: int) -> bool:
    return (
        con.execute(
            "SELECT count(*) FROM core.game WHERE game_id = ?", [game_id]
        ).fetchone()[0]
        > 0
    )


def _fix_live(
    con: duckdb.DuckDBPyConnection, game_id: int, minute: dict[str, int | None]
) -> dict[str, Any] | None:
    """Live-Fixierung; None heisst uebersprungen (Warnung, kein Abbruch)."""
    if not _game_exists(con, game_id):
        log.warning(
            "Beispiel-Fixierung: game_id %d ist nicht im Bestand — "
            "live-Fixierung uebersprungen.",
            game_id,
        )
        return None
    period = int(minute["period"])
    flat_minute = int(minute["minute"])
    added = 0 if minute["added"] is None else int(minute["added"])
    # Datenstand-first (AR-8): live nur bei In-Spiel-Daten BIS zur fixierten
    # Minute — massgeblich ist, was nach der Kappung uebrig bliebe, nicht der
    # Gesamtbestand. Sonst entstuende ein live-Spiel mit leerer Timeline.
    events_verbleibend = con.execute(
        """
        SELECT count(*) FROM stats.game_event
        WHERE game_id = ?
          AND NOT (periode > ?
                   OR (periode = ? AND minute > ?)
                   OR (periode = ? AND minute = ? AND coalesce(minute_added, 0) > ?))
        """,
        [game_id, period, period, flat_minute, period, flat_minute, added],
    ).fetchone()[0]
    if not events_verbleibend:
        log.warning(
            "Beispiel-Fixierung: Spiel %d traegt keine Events bis zur "
            "fixierten Minute — live-Fixierung uebersprungen (live braucht "
            "In-Spiel-Daten).",
            game_id,
        )
        return None
    # Kappung mit Perioden/Minuten-Semantik: alles nach dem fixierten
    # Tupel faellt weg; das Tupel (periode, minute, added) vergleicht
    # lexikographisch, added zaehlt nur innerhalb derselben Minute.
    events_entfernt = con.execute(
        """
        DELETE FROM stats.game_event
        WHERE game_id = ?
          AND (periode > ?
               OR (periode = ? AND minute > ?)
               OR (periode = ? AND minute = ? AND coalesce(minute_added, 0) > ?))
        RETURNING 1
        """,
        [game_id, period, period, flat_minute, period, flat_minute, added],
    ).fetchall()
    # Momentum lebt auf der flachen Minuten-Achse (Nachspielzeit als
    # Minute + added): alles nach dem fixierten Punkt faellt weg. In
    # Periode 1 kappt die flache Minute OHNE added: die Punkte 46..45+added
    # koennten aus geloeschten Events der 2. Halbzeit stammen — die flache
    # Achse unterscheidet 1.-HZ-Nachspielzeit nicht von der fruehen 2. HZ.
    momentum_grenze = float(flat_minute if period == 1 else flat_minute + added)
    momentum_entfernt = con.execute(
        "DELETE FROM stats.game_momentum WHERE game_id = ? AND minute > ? "
        "RETURNING 1",
        [game_id, momentum_grenze],
    ).fetchall()
    # End-Statistiken sind zur fixierten Minute nie im Datenstand: weg —
    # der live-Absence-Text der Statistiken greift.
    stats_entfernt = con.execute(
        "DELETE FROM stats.match_stats WHERE game_id = ? RETURNING 1", [game_id]
    ).fetchall()
    # Zwischenstand aus den verbleibenden Tor-Events (nie der Endstand);
    # Tore ohne Heim/Auswaerts-Zuordnung zaehlen nirgends (nie geraten).
    heim_tore, auswaerts_tore, tore_ohne_seite = con.execute(
        "SELECT count(*) FILTER (WHERE heim), count(*) FILTER (WHERE NOT heim), "
        "count(*) FILTER (WHERE heim IS NULL) "
        "FROM stats.game_event WHERE game_id = ? AND typ = 'tor'",
        [game_id],
    ).fetchone()
    if tore_ohne_seite:
        log.warning(
            "Beispiel-Fixierung: Spiel %d traegt %d verbleibende(s) "
            "Tor-Event(s) ohne Heim/Auswaerts-Zuordnung — der Zwischenstand "
            "%d:%d kann untertreiben.",
            game_id,
            tore_ohne_seite,
            heim_tore,
            auswaerts_tore,
        )
    con.execute(
        """
        UPDATE core.game
        SET status = ?, minute_period = ?, minute = ?, minute_added = ?,
            home_goals = ?, away_goals = ?
        WHERE game_id = ?
        """,
        [
            STATUS_LIVE,
            period,
            flat_minute,
            minute["added"],
            int(heim_tore),
            int(auswaerts_tore),
            game_id,
        ],
    )
    log.info(
        "Beispiel-Fixierung: Spiel %d auf live fixiert (Periode %d, Minute %d%s, "
        "Zwischenstand %d:%d; %d Event(s), %d Momentum-Punkt(e) nach der Minute "
        "und %d match_stats-Zeile(n) entfernt, Aufstellungen bleiben).",
        game_id,
        period,
        flat_minute,
        f"+{added}" if added else "",
        heim_tore,
        auswaerts_tore,
        len(events_entfernt),
        len(momentum_entfernt),
        len(stats_entfernt),
    )
    return {
        "game_id": game_id,
        "ziel_status": STATUS_LIVE,
        "minute": dict(minute),
        "zwischenstand": {"heim": int(heim_tore), "auswaerts": int(auswaerts_tore)},
    }


def _fix_anstehend(
    con: duckdb.DuckDBPyConnection, game_id: int
) -> dict[str, Any] | None:
    """Anstehend-Fixierung; None heisst uebersprungen (Warnung, kein Abbruch)."""
    if not _game_exists(con, game_id):
        log.warning(
            "Beispiel-Fixierung: game_id %d ist nicht im Bestand — "
            "anstehend-Fixierung uebersprungen.",
            game_id,
        )
        return None
    entfernt: dict[str, int] = {}
    for table in (
        "stats.game_event",
        "stats.match_stats",
        "stats.game_momentum",
        "stats.game_lineup",
    ):
        rows = con.execute(
            f"DELETE FROM {table} WHERE game_id = ? RETURNING 1", [game_id]
        ).fetchall()
        entfernt[table] = len(rows)
    # Tore NULL (unbekannt, nie 0), Minuten-Tupel NULL; Formationen gehoeren
    # zur entfernten Aufstellung und werden mit-genullt.
    con.execute(
        """
        UPDATE core.game
        SET status = ?, home_goals = NULL, away_goals = NULL,
            minute_period = NULL, minute = NULL, minute_added = NULL,
            home_formation = NULL, away_formation = NULL
        WHERE game_id = ?
        """,
        [STATUS_ANSTEHEND, game_id],
    )
    log.info(
        "Beispiel-Fixierung: Spiel %d auf anstehend fixiert (Tore NULL; "
        "%d Event(s), %d match_stats-Zeile(n), %d Momentum-Punkt(e) und "
        "%d Aufstellungs-Zeile(n) entfernt).",
        game_id,
        entfernt["stats.game_event"],
        entfernt["stats.match_stats"],
        entfernt["stats.game_momentum"],
        entfernt["stats.game_lineup"],
    )
    return {"game_id": game_id, "ziel_status": STATUS_ANSTEHEND}


def run_beispiel_step(db_path: Path, config: dict[str, Any]) -> dict[str, Any]:
    """Fixierungs-Phase gegen die Staging-DB; liefert den Manifest-Ausweis.

    ``config`` ist das Ergebnis von :func:`load_beispiel_config`. Unbekannte
    anstehend-game_ids werden mit Warnung uebersprungen (kein Abbruch);
    scheitert die live-Fixierung, bricht der Build mit SnapshotError ab.
    Der Raw-Cache wird nie angefasst, nur die Staging-DB.
    """
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Beispiel-Fixierung: Staging-DB {db_path} laesst sich nicht "
            f"oeffnen: {exc}"
        ) from exc
    try:
        spiele: list[dict[str, Any]] = []
        uebersprungen: list[int] = []

        live = _fix_live(con, config["live"]["game_id"], config["live"]["minute"])
        if live is None:
            # Ohne das live-Spiel gibt es keinen Belegfall: ein
            # --beispiel-Build ohne Fixierung muss laut fehlschlagen statt
            # still einen regulaer wirkenden Snapshot zu liefern.
            raise SnapshotError(
                "Beispiel-Fixierung: das konfigurierte live-Spiel "
                f"{config['live']['game_id']} konnte nicht fixiert werden "
                "(unbekannte game_id oder keine Events bis zur fixierten "
                "Minute) — der --beispiel-Build bricht ab."
            )
        spiele.append(live)

        for game_id in config["anstehend"]:
            fixiert = _fix_anstehend(con, int(game_id))
            if fixiert is None:
                uebersprungen.append(int(game_id))
            else:
                spiele.append(fixiert)
        if not spiele:
            # Defensive Schranke (aktuell durch den live-Guard abgedeckt):
            # ein Ausweis ganz ohne fixierte Spiele darf nie entstehen.
            raise SnapshotError(
                "Beispiel-Fixierung: kein einziges konfiguriertes Spiel "
                "wurde fixiert — der --beispiel-Build bricht ab."
            )
        return {"spiele": spiele, "uebersprungen": uebersprungen}
    except duckdb.Error as exc:
        raise SnapshotError(f"Beispiel-Fixierung: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()
