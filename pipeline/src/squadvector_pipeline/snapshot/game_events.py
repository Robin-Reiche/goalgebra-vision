"""Event-Timeline-Build-Schritt (Story 2.4): TM-Events, Sofascore, Momentum.

Laeuft nach der Match-Stats-Phase und vor dem DQ-Gate: laedt
``game_events.csv.gz`` von der verprobten TM-R2-Route (cache-first ueber
``download_raw_file``, ~42 MB, genau 1 Request beim Erst-Lauf), filtert auf
die game_ids in ``core.game`` und schreibt ``stats.game_event`` (Typ
tor/karte/wechsel, Minuten-Tupel, Kartenfarbe, Heim/Auswaerts, kanonische
Spieler-IDs, Herkunft je Zeile, AR-15) plus ``stats.game_momentum`` in die
Staging-DB.

Minuten-Tupel (AR-17): TM traegt nur flache Minuten — die Periode wird per
Schwelle abgeleitet (<= 45 -> 1, sonst 2), die Zusatzminute bleibt NULL
(ehrlich, nie geraten); Unfug-Minuten (NULL, < 1, > 130) werden mit
Zaehler verworfen, nie 0. Die Kartenfarbe kommt aus der englischen
description nur bei eindeutigem Muster (yellow/red/second yellow), sonst
NULL. Sofascore ``event/{id}/incidents`` reichert gemappte Spiele an
(echte Nachspielzeit-Tupel, incidentClass-Kartenfarbe): gewinnt je Spiel
komplett oder gar nicht, nie zeilenweise gemischt. Der incidents-Endpoint
ist nur Community-dokumentiert (Katalog, nicht live geprobt): strukturelle
Ueberraschungen degradieren mit Logzeile auf die TM-Zeilen, nie den Build.

Event-Spieler ohne core.player-Eintrag bekommen einen minimalen Nachtrag
(player_id, name) aus dem vollen TM-players-Register (dieselbe cache-first
geladene Datei des Mapping-Ingests) — kanonische IDs, unmappbare Akteure
bleiben ohne Link statt falsch zugeordnet (AR-5); Epic 3 reichert nur an.

tor_art (Story 10.3): jede Tor-Zeile traegt regular, elfmeter oder
eigentor — aus der Sofascore-incidentClass (penalty, ownGoal) oder, ohne
Anreicherung, aus der TM-description (Muster "Penalty", "Own-goal").
Quellen nie gemischt, Herkunft je Zeile ueber ``quelle`` (Sofascore vor
TM). Ein Eigentor zaehlt fuers gegnerische Team, nicht als Tor des
Schuetzen: die TM-Zeile wird auf die profitierende Seite umgehaengt (heim
und club_id gespiegelt, der Schuetze bleibt der player_id).

Momentum (Story 10.3): primaer der Sofascore-Quell-Graph
``event/{id}/graph`` je gemapptem Spiel (Produktentscheidung 2026-07-12) —
cache-first ueber den bestehenden Client, budgetiert
(game_events.request_budget), juengste Spiele zuerst, 404-Negativ-Cache.
Die Reihen tragen die Datenbasis ``sofascore_graph`` je Zeile. Die alte
Event-Formel (Tor/Karte/Wechsel-Fenster) ist ERSATZLOS geloescht: Spiele
OHNE Graph bekommen ihren Fallback erst in der Schuss-Phase
(``snapshot/shotmap.py``) als schussbasiertes Gefahren-Momentum aus
``stats.game_shot`` (Datenbasis ``schuss_xg`` oder ``schuss_zahl``). Kein
Pfad faellt still auf die alte Formel zurueck. Quell-Ausfaelle degradieren
nur die betroffenen Spiele, nie den Build.
"""

from __future__ import annotations

import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import duckdb
import polars as pl

from squadvector_core.text import normalize_name

from ..inventory.throttle import Throttle
from ..mapping.ingest import R2_BASE, download_raw_file, read_csv_gz
from . import SnapshotError
from .match_stats import (
    ABORT_STATUS_DEFAULT,
    MAX_FEHLER_SERIE_DEFAULT,
    MIN_INTERVAL_S,
    SOFASCORE_API,
    QuellenSperre,
    SofascoreClient,
    TargetGame,
    apply_kickoff_backfill,
    default_fetch_json,
    event_start_timestamp,
    is_valid_events,
    is_valid_seasons,
    parse_round_number,
    resolve_event,
    resolve_season_id,
    season_year_code,
    sperre_bilanz,
)
from .zuordnung import EventResolver

log = logging.getLogger("squadvector.snapshot")

GAME_EVENTS_FILENAME = "game_events.csv.gz"

QUELLE_TM = "transfermarkt"
QUELLE_SOFASCORE = "sofascore"

TYP_TOR = "tor"
TYP_KARTE = "karte"
TYP_WECHSEL = "wechsel"

# Tor-Art (Story 10.3): regular vom Elfmeter- und Eigentor getrennt. Fehlend
# heisst regular (Alt-Snapshot, AR-11), nie geraten.
TOR_ART_REGULAR = "regular"
TOR_ART_ELFMETER = "elfmeter"
TOR_ART_EIGENTOR = "eigentor"

# Datenbasis der Momentum-Reihe (stats.game_momentum.datenbasis, Quellwahl im
# Build): der Quell-Graph gewinnt, sonst das schussbasierte Gefahren-Momentum
# (schuss_xg in xG-Saisons, schuss_zahl in xG-freien). Die Herkunft (quelle)
# ist in allen Faellen sofascore (Graph wie Shotmap).
DATENBASIS_GRAPH = "sofascore_graph"
DATENBASIS_SCHUSS_XG = "schuss_xg"
DATENBASIS_SCHUSS_ZAHL = "schuss_zahl"

# TM-type -> kanonischer typ (Katalog Z. 3726ff). "Shootout"-Zeilen
# (Katalog-Kaveat Z. 4138, Issue #362: nicht von regulaeren Toren
# unterscheidbar) betreffen nur K.o.-Spiele — der Register-Scope traegt
# ausschliesslich Ligaspiele, im gefilterten Bestand kommen sie praktisch
# nicht vor; unbekannte Typen werden gezaehlt verworfen.
TM_TYPEN = {"Goals": TYP_TOR, "Cards": TYP_KARTE, "Substitutions": TYP_WECHSEL}

# Sort-Stabilitaet innerhalb einer Minute: Tore vor Karten vor Wechseln.
_TYP_ORDNUNG = {TYP_TOR: 0, TYP_KARTE: 1, TYP_WECHSEL: 2}

# Unfug-Grenze fuer Event-Minuten (I/O-Matrix): NULL, < 1 oder > 130 wird
# mit Zaehler verworfen, nie zu 0 erfunden (AR-17).
MAX_MINUTE = 130

# Spalten laut Datenkatalog (Z. 3726ff), auf denen der Parse aufbaut. Eine
# strukturell abweichende Datei degradiert die Phase mit Logzeile.
TM_EVENT_SPALTEN = (
    "game_id",
    "minute",
    "type",
    "club_id",
    "player_id",
    "description",
    "player_in_id",
    "player_assist_id",
)

# Kartenfarbe aus der TM-description nur bei eindeutigem Muster (englischer
# Freitext wie "1. Yellow card, Foul", "Second yellow", "Red card"): erst
# das spezifischste Muster, gemischte Treffer (yellow UND red ohne
# second-yellow) bleiben NULL.
_MUSTER_GELBROT = re.compile(r"second\s+yellow", re.IGNORECASE)
_MUSTER_GELB = re.compile(r"yellow", re.IGNORECASE)
_MUSTER_ROT = re.compile(r"\bred\b", re.IGNORECASE)

KARTE_GELB = "gelb"
KARTE_ROT = "rot"
KARTE_GELBROT = "gelbrot"

# Sofascore incidentClass -> kanonische Kartenfarbe (Katalog, Community-Doku).
_INCIDENT_KARTEN = {
    "yellow": KARTE_GELB,
    "red": KARTE_ROT,
    "yellowRed": KARTE_GELBROT,
}

# Sofascore goal-incidentClass -> tor_art (Katalog Z. 1323: regular|penalty|
# ownGoal). Ein unbekannter/fehlender Wert faellt auf regular zurueck.
_INCIDENT_TOR_ART = {
    "regular": TOR_ART_REGULAR,
    "penalty": TOR_ART_ELFMETER,
    "ownGoal": TOR_ART_EIGENTOR,
}

# TM-description -> tor_art (englischer Freitext der Goals-Zeile): Eigentor vor
# Elfmeter (ein Eigentor per Elfmeter gibt es nicht), sonst regular.
_MUSTER_EIGENTOR = re.compile(r"own[-\s]?goal", re.IGNORECASE)
_MUSTER_ELFMETER = re.compile(r"penalty", re.IGNORECASE)

# incidentType -> kanonischer typ; alles andere (period, injuryTime,
# varDecision, penaltyShootout) ist kein Timeline-Event dieser Tabelle.
_INCIDENT_TYPEN = {
    "goal": TYP_TOR,
    "card": TYP_KARTE,
    "substitution": TYP_WECHSEL,
}


def validate_game_events_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die game_events-Sektion (AR-13), analog zu match_stats."""

    def _fail(message: str) -> SnapshotError:
        return SnapshotError(f"configs/domain.yaml: {message}")

    section = domain.get("game_events")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'game_events' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k != "request_budget")
    if unknown:
        raise _fail(
            f"game_events.{unknown[0]} ist unbekannt. Erlaubt: request_budget."
        )
    budget = section.get("request_budget")
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
        raise _fail("game_events.request_budget muss eine Ganzzahl >= 0 sein.")
    return section


_MOMENTUM_GEWICHT_KEYS = (
    "schuss_basis",
    "xg",
    "tor",
    "wechsel",
    "rote_karte_shift",
    "rote_karte_aktiv",
)


def validate_momentum_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die momentum-Sektion (Story 10.3, schussbasiert).

    Die alte Event-Formel ist geloescht: eine domain.yaml mit dem alten Key
    ``fenster_minuten`` (oder ``gewichte.karte``) bricht hier mit deutscher
    Meldung ab, kein stiller Rueckfall auf die alte Formel.
    """

    def _fail(message: str) -> SnapshotError:
        return SnapshotError(f"configs/domain.yaml: {message}")

    section = domain.get("momentum")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'momentum' fehlt oder ist kein Mapping.")
    allowed = {"halbwertszeit_minuten", "glaettung_minuten", "skala", "gewichte", "kalibrierung"}
    unknown = sorted(str(k) for k in section if k not in allowed)
    if unknown:
        raise _fail(
            f"momentum.{unknown[0]} ist unbekannt. Erlaubt: "
            "halbwertszeit_minuten, glaettung_minuten, skala, gewichte, kalibrierung. "
            "Die alte Event-Formel (fenster_minuten, gewichte tor/karte/wechsel) "
            "ist ersatzlos geloescht (Story 10.3)."
        )
    for key in ("halbwertszeit_minuten", "skala"):
        value = section.get(key)
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or value <= 0
        ):
            raise _fail(f"momentum.{key} muss eine Zahl > 0 sein.")
    glaettung = section.get("glaettung_minuten")
    if not isinstance(glaettung, int) or isinstance(glaettung, bool) or glaettung < 1:
        raise _fail("momentum.glaettung_minuten muss eine Ganzzahl >= 1 sein.")
    # Gerade Fensterbreiten wuerden das zentrierte Glaettungsfenster still auf
    # die naechst-kleinere ungerade Breite schrumpfen: hart ablehnen.
    if glaettung % 2 == 0:
        raise _fail(
            "momentum.glaettung_minuten muss ungerade sein "
            "(zentriertes Glaettungsfenster)."
        )
    gewichte = section.get("gewichte")
    if not isinstance(gewichte, dict):
        raise _fail("momentum.gewichte fehlt oder ist kein Mapping.")
    if sorted(str(k) for k in gewichte) != sorted(_MOMENTUM_GEWICHT_KEYS):
        raise _fail(
            "momentum.gewichte braucht genau die Schluessel "
            "schuss_basis, xg, tor, wechsel, rote_karte_shift, rote_karte_aktiv."
        )
    for key in ("schuss_basis", "xg", "tor", "wechsel", "rote_karte_shift"):
        value = gewichte[key]
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or value < 0
        ):
            raise _fail(f"momentum.gewichte.{key} muss eine Zahl >= 0 sein.")
    # Tore und Wechsel sind Marker, nie Impulse in der Kurve (Design Note): ein
    # Tor-Impuls verschlechtert die Korrelation gegen den Referenzgraphen. Hart
    # auf 0 festgenagelt, damit die "Never"-Grenze der Story nicht per Config
    # ausgehebelt werden kann.
    for key in ("tor", "wechsel"):
        if float(gewichte[key]) != 0.0:
            raise _fail(
                f"momentum.gewichte.{key} muss 0 sein (Tore und Wechsel sind "
                "Marker auf der Zeitachse, nie Impulse in der Momentum-Kurve)."
            )
    if not isinstance(gewichte["rote_karte_aktiv"], bool):
        raise _fail("momentum.gewichte.rote_karte_aktiv muss true oder false sein.")
    if float(gewichte["schuss_basis"]) == 0.0 and float(gewichte["xg"]) == 0.0:
        raise _fail(
            "momentum.gewichte braucht schuss_basis > 0 oder xg > 0 "
            "(sonst gibt es keine schussbasierte Reihe)."
        )
    kalibrierung = section.get("kalibrierung")
    if not isinstance(kalibrierung, dict):
        raise _fail("momentum.kalibrierung fehlt oder ist kein Mapping.")
    if sorted(str(k) for k in kalibrierung) != ["holdout_anteil", "seed"]:
        raise _fail(
            "momentum.kalibrierung braucht genau die Schluessel seed, holdout_anteil."
        )
    seed = kalibrierung["seed"]
    if not isinstance(seed, int) or isinstance(seed, bool) or seed < 0:
        raise _fail("momentum.kalibrierung.seed muss eine Ganzzahl >= 0 sein.")
    holdout = kalibrierung["holdout_anteil"]
    if (
        not isinstance(holdout, (int, float))
        or isinstance(holdout, bool)
        or not 0 < holdout < 1
    ):
        raise _fail(
            "momentum.kalibrierung.holdout_anteil muss eine Zahl zwischen 0 und 1 "
            "(ausschliesslich) sein."
        )
    return section


def parse_kartenfarbe(description: Any) -> str | None:
    """Kartenfarbe aus der TM-description, konservativ: sonst NULL."""
    if description is None:
        return None
    text = str(description)
    if _MUSTER_GELBROT.search(text):
        return KARTE_GELBROT
    gelb = _MUSTER_GELB.search(text) is not None
    rot = _MUSTER_ROT.search(text) is not None
    if gelb and rot:
        return None  # mehrdeutig ("yellow" und "red" im selben Text)
    if gelb:
        return KARTE_GELB
    if rot:
        return KARTE_ROT
    return None


def parse_tor_art_tm(description: Any) -> str:
    """tor_art aus der TM-Goals-description; ohne Muster regular (nie geraten)."""
    text = str(description or "")
    if _MUSTER_EIGENTOR.search(text):
        return TOR_ART_EIGENTOR
    if _MUSTER_ELFMETER.search(text):
        return TOR_ART_ELFMETER
    return TOR_ART_REGULAR


def derive_periode(minute: int) -> int:
    """Periode aus der flachen Minute per Schwelle: <= 45 -> 1, sonst 2.

    Der Register-Scope traegt nur Ligaspiele (keine Verlaengerung): flache
    Minuten > 90 sind Nachspielzeit der zweiten Halbzeit und bleiben
    ehrlich in Periode 2 mit ihrer flachen Minute (Zusatz NULL).
    """
    return 1 if minute <= 45 else 2


@dataclass(frozen=True)
class EventZeile:
    """Eine kanonische Event-Zeile vor der Sortierung/ID-Vergabe.

    ``tor_art`` (regular/elfmeter/eigentor) traegt nur eine Tor-Zeile, sonst
    None. Bei einem Eigentor sind ``heim`` und ``club_id`` bereits auf die
    profitierende Seite umgehaengt (das Tor zaehlt fuers Gegenteam), der
    ``player_id`` bleibt der tatsaechliche Schuetze.
    """

    typ: str
    periode: int
    minute: int
    minute_added: int | None
    karten_typ: str | None
    heim: bool | None
    club_id: int | None
    player_id: int | None
    assist_player_id: int | None
    player_in_id: int | None
    quelle: str
    tor_art: str | None = None

    @property
    def minute_absolut(self) -> int:
        """Flache Spielminute inklusive Zusatz (Momentum-/Marker-Achse).

        45+2 wird 47 und ueberlappt damit rechnerisch den Beginn der
        zweiten Halbzeit — eine bewusste Naeherung: das Momentum-Fenster
        glaettet den Versatz, die Timeline zeigt weiter das echte Tupel.
        """
        return self.minute + (self.minute_added or 0)


def _as_int(value: Any) -> int | None:
    """Zell-Wert tolerant nach int; alles Unplausible bleibt NULL."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def parse_tm_events(
    frame: pl.DataFrame,
    spiele: dict[int, tuple[int | None, int | None]],
    counters: dict[str, int],
) -> dict[int, list[EventZeile]]:
    """TM-Zeilen (bereits auf core.game gefiltert) je Spiel kanonisieren.

    ``spiele``: game_id -> (home_club_id, away_club_id) fuer die
    Heim/Auswaerts-Ableitung; ein club_id ausserhalb beider Seiten bleibt
    heim NULL (unbekannt), nie geraten. Exakt identische Event-Zeilen je
    Spiel werden gezaehlt verworfen (Zaehler ``duplikate``): die
    synthetischen event_ids wuerden sie sonst am DQ-Check vorbeischleusen.
    """
    events: dict[int, list[EventZeile]] = {}
    gesehen: dict[int, set[EventZeile]] = {}
    for row in frame.iter_rows(named=True):
        typ = TM_TYPEN.get(str(row.get("type") or ""))
        if typ is None:
            counters["verworfene_typen"] += 1
            continue
        minute = _as_int(row.get("minute"))
        if minute is None or not 1 <= minute <= MAX_MINUTE:
            counters["verworfene_minuten"] += 1
            continue
        game_id = _as_int(row.get("game_id"))
        if game_id is None:
            # Eigener Zaehler: eine Zeile ohne game_id ist kein fremder
            # Typ — die Summary soll die Wahrheit erzaehlen.
            counters["ohne_game_id"] = counters.get("ohne_game_id", 0) + 1
            continue
        club_id = _as_int(row.get("club_id"))
        home_id, away_id = spiele.get(game_id, (None, None))
        heim: bool | None = None
        if club_id is not None:
            if home_id is not None and club_id == home_id:
                heim = True
            elif away_id is not None and club_id == away_id:
                heim = False
        tor_art = parse_tor_art_tm(row.get("description")) if typ == TYP_TOR else None
        # Eigentor zaehlt fuers Gegenteam (die 751-Zeilen-Korrektur): heim und
        # club_id auf die profitierende Seite umhaengen, der Schuetze
        # (player_id) bleibt unveraendert. Ohne bekannte Seite ODER ohne
        # bekannten Gegnerverein (gegner_id None) bleibt die Zuordnung
        # unangetastet (nie auf einen unbekannten Verein kippen, nie geraten).
        if tor_art == TOR_ART_EIGENTOR and heim is not None:
            gegner_id = away_id if heim else home_id
            if gegner_id is not None:
                club_id = gegner_id
                heim = not heim
        zeile = EventZeile(
            typ=typ,
            periode=derive_periode(minute),
            minute=minute,
            minute_added=None,  # TM traegt keine Zusatzminute (ehrlich)
            karten_typ=(
                parse_kartenfarbe(row.get("description"))
                if typ == TYP_KARTE
                else None
            ),
            heim=heim,
            club_id=club_id,
            player_id=_as_int(row.get("player_id")),
            assist_player_id=(
                _as_int(row.get("player_assist_id")) if typ == TYP_TOR else None
            ),
            player_in_id=(
                _as_int(row.get("player_in_id")) if typ == TYP_WECHSEL else None
            ),
            quelle=QUELLE_TM,
            tor_art=tor_art,
        )
        if zeile in gesehen.setdefault(game_id, set()):
            counters["duplikate"] = counters.get("duplikate", 0) + 1
            continue
        gesehen[game_id].add(zeile)
        events.setdefault(game_id, []).append(zeile)
    return events


def is_valid_incidents(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("incidents"), list)


def is_valid_graph(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("graphPoints"), list)


def _kandidaten_lookup(
    zeilen: list[EventZeile], spieler_namen: dict[int, str]
) -> dict[str, int | None]:
    """Normalisierter Name -> kanonische player_id der TM-Events des Spiels.

    Mehrdeutige Namen (zwei Kandidaten, gleicher normalisierter Name)
    werden None: nie falsch zuordnen (AR-5).
    """
    lookup: dict[str, int | None] = {}
    ids: set[int] = set()
    for zeile in zeilen:
        for pid in (zeile.player_id, zeile.assist_player_id, zeile.player_in_id):
            if pid is not None:
                ids.add(pid)
    for pid in ids:
        key = normalize_name(spieler_namen.get(pid))
        if not key:
            continue
        if key in lookup and lookup[key] != pid:
            lookup[key] = None  # mehrdeutig
        else:
            lookup[key] = pid
    return lookup


def _incident_spieler_id(
    spieler: Any, kandidaten: dict[str, int | None]
) -> int | None:
    """Kanonische player_id eines incidents-Spielers per Namens-Match.

    Sofascore traegt eigene Spieler-IDs — kanonisch sind TM-IDs: der Match
    laeuft ueber den normalisierten Namen gegen die TM-Event-Spieler
    desselben Spiels. Kein Treffer heisst Referenz ohne Link (AR-5).
    """
    if not isinstance(spieler, dict):
        return None
    name = spieler.get("name") or spieler.get("shortName")
    if not isinstance(name, str):
        return None
    return kandidaten.get(normalize_name(name))


def parse_incidents(
    payload: Any,
    *,
    home_club_id: int | None,
    away_club_id: int | None,
    kandidaten: dict[str, int | None],
    counters: dict[str, int] | None = None,
) -> list[EventZeile] | None:
    """Kanonische Zeilen aus einer incidents-Antwort; None bei Struktur-Bruch.

    Der Endpoint ist nur Community-dokumentiert: jede relevante Zeile
    (goal/card/substitution), die nicht dem dokumentierten Vertrag folgt,
    macht die GANZE Antwort unbrauchbar (None) — der Aufrufer bleibt dann
    bei den TM-Zeilen. Nie zeilenweise mischen, nie eine halbe Timeline.
    """
    if not is_valid_incidents(payload):
        return None
    zeilen: list[EventZeile] = []
    for incident in payload["incidents"]:
        if not isinstance(incident, dict):
            return None
        typ = _INCIDENT_TYPEN.get(str(incident.get("incidentType") or ""))
        if typ is None:
            continue  # period/injuryTime/varDecision/...: kein Timeline-Event
        minute = _as_int(incident.get("time"))
        if minute is None:
            return None  # relevantes Event ohne Minuten-Zahl: Vertragsbruch
        if not 1 <= minute <= MAX_MINUTE:
            # Sofascore nutzt negative Zeiten fuer Ereignisse vor Anpfiff
            # bzw. nach Abpfiff (z. B. Karte gegen die Bank): auf der
            # Spielminuten-Achse nicht abbildbar — Einzelfall ueberspringen,
            # kein Vertragsbruch der ganzen Antwort.
            continue
        added = _as_int(incident.get("addedTime"))
        if added is not None and added < 1:
            added = None  # 0/negativ heisst keine Zusatzminute, nie 0
        if added is not None and minute + added > MAX_MINUTE:
            # Zusatz ohne Obergrenze wuerde die flache Achse (und damit
            # die Momentum-Reihe) auf Unfug-Laengen strecken: oberhalb
            # der MAX_MINUTE-Grenze wird der Zusatz gezaehlt verworfen,
            # die flache Minute bleibt.
            if counters is not None:
                counters["verworfene_zusatzminuten"] = (
                    counters.get("verworfene_zusatzminuten", 0) + 1
                )
            added = None
        is_home = incident.get("isHome")
        heim = is_home if isinstance(is_home, bool) else None
        club_id = None
        if heim is True:
            club_id = home_club_id
        elif heim is False:
            club_id = away_club_id
        karten_typ = None
        tor_art = None
        if typ == TYP_KARTE:
            karten_typ = _INCIDENT_KARTEN.get(str(incident.get("incidentClass") or ""))
        if typ == TYP_WECHSEL:
            player_id = _incident_spieler_id(incident.get("playerOut"), kandidaten)
            player_in_id = _incident_spieler_id(incident.get("playerIn"), kandidaten)
            assist_id = None
        else:
            player_id = _incident_spieler_id(incident.get("player"), kandidaten)
            player_in_id = None
            assist_id = (
                _incident_spieler_id(incident.get("assist1"), kandidaten)
                if typ == TYP_TOR
                else None
            )
            if typ == TYP_TOR:
                # tor_art aus der incidentClass; unbekannt/fehlend -> regular.
                # Sofascore fuehrt ein Eigentor bereits mit isHome der
                # PROFITIERENDEN Mannschaft (die Quelle kreditiert das richtige
                # Team) und dem Schuetzen als ``player`` — deshalb wird heim
                # hier NICHT gespiegelt, anders als bei der TM-Zeile.
                tor_art = _INCIDENT_TOR_ART.get(
                    str(incident.get("incidentClass") or ""), TOR_ART_REGULAR
                )
        zeilen.append(
            EventZeile(
                typ=typ,
                periode=derive_periode(minute),
                minute=minute,
                minute_added=added,
                karten_typ=karten_typ,
                heim=heim,
                club_id=club_id,
                player_id=player_id,
                assist_player_id=assist_id,
                player_in_id=player_in_id,
                quelle=QUELLE_SOFASCORE,
                tor_art=tor_art,
            )
        )
    return zeilen


def sortiere_events(zeilen: list[EventZeile]) -> list[EventZeile]:
    """Minutenreihenfolge, sort-stabil: Periode, Minute, Zusatz, Typ, Spieler."""
    return sorted(
        zeilen,
        key=lambda z: (
            z.periode,
            z.minute,
            z.minute_added or 0,
            _TYP_ORDNUNG.get(z.typ, 9),
            z.player_id or 0,
        ),
    )


def compute_shot_momentum(
    schuesse: list[tuple[float, bool, float | None]],
    rote_karten: list[tuple[float, bool]],
    *,
    halbwertszeit_minuten: float,
    glaettung_minuten: int,
    skala: float,
    schuss_basis: float,
    xg_gewicht: float,
    rote_karte_shift: float,
    rote_karte_aktiv: bool,
) -> list[tuple[float, float]]:
    """Schussbasiertes Gefahren-Momentum: (minute, wert) mit wert -100..100.

    Je Schuss ein kausaler Impuls mit exponentiellem Nachhall (Halbwertszeit
    halbwertszeit_minuten), aufsummiert je Spielminute m ueber alle Schuesse mit
    t_e <= m: S(m) = Summe w_e * exp(-ln2 * (m - t_e) / halbwertszeit) mit
    Vorzeichen + fuer Heim, - fuer Auswaerts. Schuss-Gewicht w_e = schuss_basis +
    xg_gewicht * xg_e (xg None in xG-freien Saisons: nur schuss_basis). Rote
    Karten sind ein anhaltender Versatz zum Gegenteam der karteten Mannschaft
    (nur wenn rote_karte_aktiv). Nach zentrierter Glaettung ueber
    glaettung_minuten: M(m) = 100 * tanh(geglaettet(S)(m) / skala), positiv =
    Heim. Die Reihe deckt die gesamte Spielzeit inklusive Nachspielzeit ab
    (mindestens 90, sonst bis zur letzten Schuss-/Karten-Minute). Ohne
    beitragende Ereignisse gibt es keine Reihe (leere Liste).
    """
    schuesse = [(t, heim, xg) for t, heim, xg in schuesse if t is not None]
    karten = rote_karten if rote_karte_aktiv else []
    if not schuesse and not karten:
        return []
    letzte = max(
        [t for t, _, _ in schuesse] + [t for t, _ in karten] + [90.0]
    )
    ende = max(90, int(math.ceil(letzte)))
    ln2 = math.log(2.0)
    roh: list[float] = []
    for minute in range(1, ende + 1):
        s = 0.0
        for t, heim, xg in schuesse:
            if t > minute:
                continue
            # xg auf >= 0 klemmen (H4): ein negativer xg (malformter Payload)
            # wuerde sonst das Impuls-Vorzeichen kippen (Heim-Schuss zaehlte als
            # Auswaerts-Druck). Das Gewicht bleibt so immer >= 0.
            gewicht = schuss_basis + xg_gewicht * max(0.0, xg if xg is not None else 0.0)
            impuls = gewicht * math.exp(-ln2 * (minute - t) / halbwertszeit_minuten)
            s += impuls if heim else -impuls
        for t, heim_kartiert in karten:
            if t > minute:
                continue
            # Die kartierte Mannschaft verliert Momentum -> das Gegenteam
            # gewinnt (anhaltender Versatz, kein Nachhall).
            s += -rote_karte_shift if heim_kartiert else rote_karte_shift
        roh.append(s)
    # Zentrierter gleitender Mittelwert ueber glaettung_minuten.
    halb = max(0, (glaettung_minuten - 1) // 2)
    geglaettet = [
        sum(roh[max(0, i - halb) : i + halb + 1])
        / len(roh[max(0, i - halb) : i + halb + 1])
        for i in range(len(roh))
    ]
    return [
        (float(minute), round(100.0 * math.tanh(geglaettet[minute - 1] / skala), 2))
        for minute in range(1, ende + 1)
    ]


def parse_graph_points(payload: Any) -> list[tuple[float, float]] | None:
    """(minute, wert)-Punkte aus einer graph-Antwort (Katalog, verprobt).

    Nachspielzeit kommt als Dezimalschritt (z. B. 90.5); Werte ausserhalb
    -100..100, Minuten < 1 (die Chart-Achse beginnt bei 1) oder
    unplausible Zellen machen die Antwort unbrauchbar (None): lieber
    keine Reihe als eine geratene. Doppelte Minuten werden dedupliziert
    (erste gewinnt): (game_id, minute) muss eindeutig bleiben, sonst
    blockiert der kritische DQ-Duplikat-Check die Aktivierung.
    """
    if not is_valid_graph(payload):
        return None
    punkte: list[tuple[float, float]] = []
    minuten_gesehen: set[float] = set()
    for punkt in payload["graphPoints"]:
        if not isinstance(punkt, dict):
            return None
        minute = punkt.get("minute")
        wert = punkt.get("value")
        if (
            isinstance(minute, bool)
            or not isinstance(minute, (int, float))
            or isinstance(wert, bool)
            or not isinstance(wert, (int, float))
            or not -100 <= wert <= 100
            or not 1 <= minute <= MAX_MINUTE
        ):
            return None
        if float(minute) in minuten_gesehen:
            continue  # Duplikat-Minute: erste gewinnt
        minuten_gesehen.add(float(minute))
        punkte.append((float(minute), float(wert)))
    return punkte or None


def _lade_tm_events(
    data_dir: Path, game_ids: set[int]
) -> pl.DataFrame | None:
    """game_events.csv.gz cache-first laden und auf den Bestand filtern.

    None heisst Degradation (Download-/Parse-Fehler oder Katalog-Abweichung)
    mit Logzeile — die Phase legt dann nur leere Tabellen an, der Build
    laeuft weiter.
    """
    target = data_dir / "raw" / "transfermarkt" / GAME_EVENTS_FILENAME
    if not target.exists():
        try:
            download_raw_file(
                f"{R2_BASE}/{GAME_EVENTS_FILENAME}", target, "transfermarkt"
            )
        except SnapshotError as exc:
            log.warning(
                "Events: %s laesst sich nicht laden (%s) — Phase degradiert, "
                "keine Event-Zeilen in diesem Build.",
                GAME_EVENTS_FILENAME,
                exc,
            )
            return None
    try:
        frame = read_csv_gz(target)
    except SnapshotError as exc:
        # read_csv_gz hat die kaputte Cache-Datei bereits entfernt: der
        # naechste Lauf laedt frisch — hier nur degradieren.
        log.warning(
            "Events: %s ist nicht lesbar (%s) — Phase degradiert.",
            GAME_EVENTS_FILENAME,
            exc,
        )
        return None
    missing = [c for c in TM_EVENT_SPALTEN if c not in frame.columns]
    if missing:
        log.warning(
            "Events: %s weicht strukturell vom Datenkatalog ab "
            "(fehlende Spalte(n): %s) — Phase degradiert.",
            GAME_EVENTS_FILENAME,
            ", ".join(missing),
        )
        return None
    frame = frame.with_columns(pl.col("game_id").cast(pl.Int64, strict=False))
    return frame.filter(pl.col("game_id").is_in(sorted(game_ids)))


def _spieler_namen(
    data_dir: Path, player_ids: set[int]
) -> dict[int, str] | None:
    """id -> name aus dem vollen TM-players-Register (nur benoetigte IDs).

    Die Datei liegt cache-first unter data/raw/transfermarkt/ (der
    Mapping-Ingest hat sie geladen); ein Lesefehler degradiert nur den
    Namens-Nachtrag, nie die Event-Zeilen.
    """
    if not player_ids:
        return {}
    path = data_dir / "raw" / "transfermarkt" / "players.csv.gz"
    try:
        frame = read_csv_gz(path)
    except SnapshotError as exc:
        log.warning(
            "Events: players.csv.gz ist nicht lesbar (%s) — Event-Spieler "
            "bleiben ohne Namens-Nachtrag.",
            exc,
        )
        return None
    if "player_id" not in frame.columns or "name" not in frame.columns:
        log.warning(
            "Events: players.csv.gz ohne player_id/name-Spalten — "
            "Event-Spieler bleiben ohne Namens-Nachtrag."
        )
        return None
    frame = frame.with_columns(pl.col("player_id").cast(pl.Int64, strict=False))
    gefiltert = frame.filter(pl.col("player_id").is_in(sorted(player_ids)))
    namen: dict[int, str] = {}
    for pid, name in zip(gefiltert["player_id"], gefiltert["name"]):
        if pid is not None and name is not None and str(name).strip():
            namen[int(pid)] = str(name)
    return namen


def _anzahl_spieler_links(zeilen: list[EventZeile]) -> int:
    """Anzahl aufgeloester Spieler-Links (Spieler, Vorlage, Einwechslung).

    Vergleichsmass der Anreicherung: Sofascore-Zeilen ersetzen TM-Zeilen
    nur, wenn sie mindestens genauso viele kanonische player_ids tragen —
    verlinkte Zeilen nie gegen unverlinkte tauschen (AR-5).
    """
    return sum(
        1
        for zeile in zeilen
        for pid in (zeile.player_id, zeile.assist_player_id, zeile.player_in_id)
        if pid is not None
    )


def _event_player_ids(events: dict[int, list[EventZeile]]) -> set[int]:
    ids: set[int] = set()
    for zeilen in events.values():
        for zeile in zeilen:
            for pid in (zeile.player_id, zeile.assist_player_id, zeile.player_in_id):
                if pid is not None:
                    ids.add(pid)
    return ids


def run_game_events_step(
    db_path: Path,
    data_dir: Path,
    replacements: dict[str, str],
    *,
    config: dict[str, Any],
    tournaments: dict[str, int],
    fuzzy_threshold: float = 0.80,
    sofascore: dict[str, Any] | None = None,
    strip_fields: dict[str, list[str]] | None = None,
    resolver: EventResolver | None = None,
    fetch_json: Callable[[str], Any] = default_fetch_json,
    throttle: Throttle | None = None,
) -> dict[str, Any]:
    """Schreibt stats.game_event und stats.game_momentum, degradierend.

    ``config`` ist die validierte game_events-Sektion (request_budget);
    ``tournaments`` (Wettbewerbs-Code -> Sofascore-Turnier-ID) und
    ``fuzzy_threshold`` kommen aus der validierten match_stats-Sektion —
    der Build reicht beides durch (dieselbe Zuordnung, genau eine Quelle,
    AR-13). ``sofascore``/``strip_fields`` tragen Sperr-Codes, Fehler-Serie
    und den Art.-9-Strip; ``resolver`` ist die geteilte, persistierte
    Zuordnung aus der Match-Stats-Phase — diese Phase fuzzt NICHT ein zweites
    Mal (Story 10.1). ``fetch_json``/``throttle`` sind fuer Tests injizierbar
    (netzfrei). Reihenfolge der Sofascore-Abrufe (Momentum-Graph primaer,
    dann incidents-Anreicherung): juengste beendete Spiele zuerst
    (kickoff_utc ist kein Filter mehr — Datenparitaet 2026-07-13). Auch diese
    Reihenfolge bleibt unveraendert: Round-Robin gehoert ausschliesslich in
    den Backfill (snapshot/backfill.py). Gecachtes ist gratis, der Backfill
    laeuft inkrementell ueber Builds. Gematchte Spiele ohne kickoff_utc
    bekommen die Anstosszeit aus dem Sofascore-startTimestamp nachgetragen
    (ESPN bleibt Primaerquelle). Die Momentum-Reihe traegt hier NUR den
    Quell-Graph (Datenbasis sofascore_graph); der schussbasierte Fallback fuer
    Spiele ohne Graph entsteht spaeter in der Schuss-Phase (snapshot/shotmap.py).
    """
    budget = int(config["request_budget"])
    backfill_cfg = (sofascore or {}).get("backfill", {})
    abort_status = backfill_cfg.get("abort_on_status", ABORT_STATUS_DEFAULT)
    max_fehler_serie = int(
        backfill_cfg.get("max_fehler_serie", MAX_FEHLER_SERIE_DEFAULT)
    )
    resolver = resolver if resolver is not None else EventResolver(data_dir)
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Events: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        con.execute(
            "CREATE TABLE stats.game_event ("
            "game_id BIGINT, event_id VARCHAR, typ VARCHAR, periode BIGINT, "
            "minute BIGINT, minute_added BIGINT, karten_typ VARCHAR, "
            "heim BOOLEAN, club_id BIGINT, player_id BIGINT, "
            "assist_player_id BIGINT, player_in_id BIGINT, quelle VARCHAR, "
            "tor_art VARCHAR)"
        )
        # datenbasis (Story 10.3): sofascore_graph hier, schuss_xg/schuss_zahl
        # traegt der Fallback der Schuss-Phase; quelle bleibt die Herkunft. Das
        # ist ein ANDERES Vokabular als stats.game_shot.datenbasis
        # (mit-xg/ohne-xg): zwei Bedeutungen unter demselben Spaltennamen, je
        # Tabelle getrennt — nie tabellenuebergreifend joinen.
        con.execute(
            "CREATE TABLE stats.game_momentum ("
            "game_id BIGINT, minute DOUBLE, wert DOUBLE, datenbasis VARCHAR, "
            "quelle VARCHAR)"
        )
        games = con.execute(
            "SELECT game_id, competition_id, season, round, date, "
            "home_club_id, away_club_id, home_club_name, away_club_name, "
            "kickoff_utc, status FROM core.game ORDER BY game_id"
        ).fetchall()

        summary: dict[str, Any] = {
            "spiele_mit_events": 0,
            "tm_zeilen": 0,
            "event_zeilen": 0,
            "verworfene_minuten": 0,
            "verworfene_typen": 0,
            "ohne_game_id": 0,
            "duplikate": 0,
            "verworfene_zusatzminuten": 0,
            "nachtrag_spieler": 0,
            "nachtrag_ohne_name": 0,
            "sofascore_spiele": 0,
            "sofascore_strukturfehler": 0,
            "anreicherung_verworfen": 0,
            "momentum_reihen_graph": 0,
            "graph_geladen": 0,
            "graph_cache": 0,
            "requests": 0,
            "cache_treffer": 0,
            "uebersprungen_404": 0,
            "budget_offen": 0,
            "quell_fehler": 0,
            "unzuordenbar": 0,
            # Spiele ohne kickoff_utc, deren Anstosszeit aus dem
            # Sofascore-startTimestamp nachgetragen wurde.
            "kickoff_backfill": 0,
            # Zuordnungs-Kollisionen und Request-/Sperr-Bilanz (Story 10.1).
            "kollisionen": 0,
            "endpunkte": {},
            "sperre": None,
        }
        if not games:
            log.info("Events: 0 Spiele im Bestand — nichts zu holen.")
            return summary

        spiele_clubs = {
            int(row[0]): (
                None if row[5] is None else int(row[5]),
                None if row[6] is None else int(row[6]),
            )
            for row in games
        }
        frame = _lade_tm_events(data_dir, set(spiele_clubs))
        events: dict[int, list[EventZeile]] = {}
        if frame is not None:
            summary["tm_zeilen"] = frame.height
            counters = {
                "verworfene_minuten": 0,
                "verworfene_typen": 0,
                "ohne_game_id": 0,
                "duplikate": 0,
            }
            events = parse_tm_events(frame, spiele_clubs, counters)
            summary["verworfene_minuten"] = counters["verworfene_minuten"]
            summary["verworfene_typen"] = counters["verworfene_typen"]
            summary["ohne_game_id"] = counters["ohne_game_id"]
            summary["duplikate"] = counters["duplikate"]
            if counters["verworfene_minuten"]:
                log.info(
                    "Events: %d TM-Zeile(n) mit Unfug-Minute (NULL, < 1 "
                    "oder > %d) verworfen.",
                    counters["verworfene_minuten"],
                    MAX_MINUTE,
                )
            if counters["duplikate"]:
                log.info(
                    "Events: %d exakt identische TM-Event-Zeile(n) je Spiel "
                    "verworfen (Duplikate).",
                    counters["duplikate"],
                )
            if counters["ohne_game_id"]:
                log.info(
                    "Events: %d TM-Zeile(n) ohne game_id verworfen.",
                    counters["ohne_game_id"],
                )

        # Spieler-Namen fuer Nachtrag und Sofascore-Namens-Match: einmal aus
        # dem vollen Register geladen (nur die benoetigten IDs).
        event_pids = _event_player_ids(events)
        spieler_namen = _spieler_namen(data_dir, event_pids)
        if spieler_namen is None and events:
            # Ohne Register-Lookup keine Anreicherung: Sofascore-Zeilen
            # kaemen ohne kanonische player_ids und wuerden verlinkte
            # TM-Zeilen ersetzen — das darf nie passieren (AR-5).
            log.warning(
                "Events: Spieler-Register nicht verfuegbar — die Sofascore-"
                "Anreicherung entfaellt in diesem Lauf, die TM-Zeilen mit "
                "kanonischen player_ids bleiben die Quelle."
            )

        # core.player-Nachtrag (AR-5): Event-Spieler ohne Register-Eintrag
        # bekommen eine Minimal-Zeile (player_id, name), Rest NULL.
        if event_pids:
            vorhandene = {
                int(row[0])
                for row in con.execute("SELECT player_id FROM core.player").fetchall()
            }
            fehlende = sorted(event_pids - vorhandene)
            if fehlende and spieler_namen is not None:
                nachtrag = [
                    [pid, spieler_namen[pid]]
                    for pid in fehlende
                    if pid in spieler_namen
                ]
                ohne_name = len(fehlende) - len(nachtrag)
                if nachtrag:
                    con.executemany(
                        "INSERT INTO core.player (player_id, name) VALUES (?, ?)",
                        nachtrag,
                    )
                summary["nachtrag_spieler"] = len(nachtrag)
                summary["nachtrag_ohne_name"] = ohne_name
                log.info(
                    "Events: %d Event-Spieler ohne core.player-Eintrag als "
                    "Minimal-Zeile (player_id, name) nachgetragen"
                    "%s.",
                    len(nachtrag),
                    (
                        f", {ohne_name} ID(s) fehlen auch im vollen "
                        "players-Register und bleiben ohne Link"
                        if ohne_name
                        else ""
                    ),
                )
            elif fehlende:
                summary["nachtrag_ohne_name"] = len(fehlende)

        # Sofascore-Abrufe je gemapptem beendetem Spiel, juengste zuerst
        # (Backfill-Reihenfolge wie Match-Stats; kickoff_utc ist seit der
        # Datenparitaet 2026-07-13 kein Filter mehr); ein Budget fuer
        # Discovery, graph UND incidents. Der Momentum-Graph ist die
        # Primaerquelle (Produktentscheidung 2026-07-12) und wird deshalb
        # je Spiel VOR den incidents geholt — das Budget fliesst zuerst
        # in die Graphen.
        client = SofascoreClient(
            data_dir,
            budget,
            fetch_json,
            throttle or Throttle(MIN_INTERVAL_S),
            summary,
            label="Events",
            abort_status=abort_status,
            max_fehler_serie=max_fehler_serie,
            strip_fields=strip_fields,
        )
        targets: list[TargetGame] = []
        ohne_kickoff: set[int] = set()
        for row in sorted(
            (r for r in games if r[10] == "beendet" and r[4] is not None),
            key=lambda r: (r[4], r[0]),
            reverse=True,
        ):
            comp = None if row[1] is None else str(row[1])
            round_number = parse_round_number(row[3])
            if (
                comp not in tournaments
                or round_number is None
                or row[2] is None
                or not row[7]
                or not row[8]
            ):
                continue
            if row[9] is None:
                ohne_kickoff.add(int(row[0]))
            targets.append(
                TargetGame(
                    game_id=int(row[0]),
                    competition_id=comp,
                    season=int(row[2]),
                    round_number=round_number,
                    date=row[4],
                    home_name=str(row[7]),
                    away_name=str(row[8]),
                )
            )

        season_payloads: dict[int, Any] = {}
        events_payloads: dict[tuple[int, int, int], Any] = {}
        graph_reihen: dict[int, list[tuple[float, float]]] = {}
        kickoff_backfills: dict[int, tuple[str, int]] = {}
        # TM-Zeilen vor der Sofascore-Anreicherung: eine Zuordnungs-Kollision
        # macht die Anreicherung rueckgaengig, ohne die TM-Timeline zu
        # verlieren.
        tm_vor_anreicherung: dict[int, list[EventZeile]] = {}
        letztes_spiel: int | None = None
        try:
            for game in targets:
                tournament_id = tournaments[game.competition_id]
                if tournament_id not in season_payloads:
                    payload, status = client.get(
                        f"{SOFASCORE_API}/unique-tournament/{tournament_id}/seasons",
                        f"seasons_{tournament_id}.json",
                        is_valid_seasons,
                    )
                    if status == "kein_budget":
                        summary["budget_offen"] += 1
                        continue
                    season_payloads[tournament_id] = payload
                seasons = season_payloads[tournament_id]
                if seasons is None:
                    summary["quell_fehler"] += 1
                    continue
                season_id = resolve_season_id(seasons, game.season)
                if season_id is None:
                    summary["unzuordenbar"] += 1
                    log.debug(
                        "Events: Saison %s (%s) nicht in der Sofascore-seasons-"
                        "Liste von Turnier %d — Spiel %d bleibt ohne Anreicherung.",
                        game.season,
                        season_year_code(game.season),
                        tournament_id,
                        game.game_id,
                    )
                    continue
                events_key = (tournament_id, season_id, game.round_number)
                if events_key not in events_payloads:
                    payload, status = client.get(
                        f"{SOFASCORE_API}/unique-tournament/{tournament_id}"
                        f"/season/{season_id}/events/round/{game.round_number}",
                        f"events_{tournament_id}_{season_id}_r{game.round_number}.json",
                        is_valid_events,
                    )
                    if status == "kein_budget":
                        summary["budget_offen"] += 1
                        continue
                    events_payloads[events_key] = payload
                    if payload is not None:
                        resolver.merke_events(payload["events"])
                        if payload.get("hasNextPage"):
                            # Der Datenkatalog dokumentiert fuer events/round/{r}
                            # keinen Seiten-Parameter: weitere Seiten sind nicht
                            # abrufbar — sichtbar machen statt still verlieren.
                            log.warning(
                                "Events: Runden-Events von Turnier %d, Saison %d, "
                                "Runde %d melden hasNextPage — der Katalog "
                                "dokumentiert keinen Seiten-Parameter, weitere "
                                "Seiten bleiben ungeholt (Events dieser Runde "
                                "koennten fehlen).",
                                tournament_id,
                                season_id,
                                game.round_number,
                            )
                round_events = events_payloads[events_key]
                if round_events is None:
                    summary["quell_fehler"] += 1
                    continue
                # Geteilter Resolver (Story 10.1): keine zweite Fuzzy-Runde —
                # die Match-Stats-Phase hat die Zuordnung schon gemacht, hier
                # wird sie nur gelesen.
                event_id, event = resolve_event(
                    resolver, game, round_events["events"], fuzzy_threshold, replacements
                )
                if event_id is None:
                    summary["unzuordenbar"] += 1
                    continue

                # kickoff_utc-Backfill (Datenparitaet 2026-07-13): nur fuer
                # Spiele OHNE Anstosszeit — ESPN bleibt Primaerquelle, vorhandene
                # Werte werden nie ueberschrieben (apply_kickoff_backfill). Die
                # Match-Stats-Phase hat den Grossteil bereits nachgetragen;
                # hier zaehlen nur Spiele, die erst diese Phase gematcht hat.
                if event is not None and game.game_id in ohne_kickoff:
                    start = event_start_timestamp(event)
                    if start is not None:
                        kickoff_backfills[game.game_id] = (game.competition_id, start)

                # Momentum-Primaerquelle: der Quell-Graph wird fuer JEDES
                # gemappte Spiel geholt (nicht mehr nur als Fallback) — die
                # eigene Event-Berechnung greift spaeter nur fuer Spiele, die
                # hier ohne Graph bleiben. Budget-Blockade zaehlt je Spiel
                # genau einmal als offen.
                budget_gemeldet = False
                payload, status = client.get(
                    f"{SOFASCORE_API}/event/{event_id}/graph",
                    f"graph_{event_id}.json",
                    is_valid_graph,
                )
                if status == "kein_budget":
                    summary["budget_offen"] += 1
                    budget_gemeldet = True
                elif payload is None:
                    if status == "fehler":
                        summary["quell_fehler"] += 1
                else:
                    punkte = parse_graph_points(payload)
                    if punkte is None:
                        summary["sofascore_strukturfehler"] += 1
                        log.info(
                            "Events: graph-Antwort fuer Event %d (Spiel %d) "
                            "weicht strukturell ab — Momentum faellt auf die "
                            "eigene Berechnung zurueck.",
                            event_id,
                            game.game_id,
                        )
                    else:
                        if status == "netz":
                            summary["graph_geladen"] += 1
                        elif status == "cache":
                            summary["graph_cache"] += 1
                        graph_reihen[game.game_id] = punkte
                        letztes_spiel = game.game_id

                tm_zeilen = events.get(game.game_id)
                if tm_zeilen and spieler_namen is None:
                    # Anreicherungs-Guard (AR-5): ohne Register-Lookup keine
                    # incidents — die Warnung stand einmalig vor der Schleife.
                    pass
                elif tm_zeilen:
                    # Anreicherung: incidents gewinnen je Spiel komplett.
                    payload, status = client.get(
                        f"{SOFASCORE_API}/event/{event_id}/incidents",
                        f"incidents_{event_id}.json",
                        is_valid_incidents,
                    )
                    if status == "kein_budget":
                        if not budget_gemeldet:
                            summary["budget_offen"] += 1
                        continue
                    if payload is None:
                        if status == "fehler":
                            summary["quell_fehler"] += 1
                        # 404/Fehler: TM-Zeilen bleiben die Timeline-Quelle.
                    else:
                        kandidaten = _kandidaten_lookup(tm_zeilen, spieler_namen)
                        zeilen = parse_incidents(
                            payload,
                            home_club_id=spiele_clubs[game.game_id][0],
                            away_club_id=spiele_clubs[game.game_id][1],
                            kandidaten=kandidaten,
                            counters=summary,
                        )
                        if zeilen is None:
                            # Community-dokumentierter Endpoint: strukturelle
                            # Ueberraschung degradiert auf TM (kein Abbruch).
                            summary["sofascore_strukturfehler"] += 1
                            log.info(
                                "Events: incidents-Antwort fuer Event %d (Spiel %d) "
                                "weicht strukturell ab — TM-Zeilen bleiben die Quelle.",
                                event_id,
                                game.game_id,
                            )
                        elif not zeilen:
                            log.info(
                                "Events: incidents fuer Event %d (Spiel %d) ohne "
                                "Timeline-Ereignisse — TM-Zeilen bleiben die Quelle.",
                                event_id,
                                game.game_id,
                            )
                        elif (
                            _anzahl_spieler_links(zeilen)
                            >= _anzahl_spieler_links(tm_zeilen)
                        ):
                            tm_vor_anreicherung[game.game_id] = tm_zeilen
                            events[game.game_id] = zeilen
                            summary["sofascore_spiele"] += 1
                            letztes_spiel = game.game_id
                        else:
                            # Verlinkte TM-Zeilen nie gegen schlechter
                            # aufgeloeste Sofascore-Zeilen tauschen (AR-5).
                            summary["anreicherung_verworfen"] += 1
                            log.info(
                                "Events: incidents fuer Event %d (Spiel %d) "
                                "loesen weniger Spieler-Links auf als die "
                                "TM-Zeilen — TM bleibt die Quelle.",
                                event_id,
                                game.game_id,
                            )
        except QuellenSperre as exc:
            # Phasengrenze: nur diese Quelle stoppt. Die TM-Timeline und alles
            # bis hierhin Geholte bleiben, der Build laeuft weiter (NFR-3).
            summary["sperre"] = sperre_bilanz(exc, client, letztes_spiel)
            log.warning("Events: %s", exc)

        # Zuordnungs-Kollisionen (Story 10.1): betroffene Spiele verlieren
        # Quell-Graph und Quell-Anreicherung wieder — sie koennten aus dem
        # Event eines anderen Spiels stammen. Die TM-Zeilen bleiben.
        if resolver.kollidierte_spiele:
            summary["kollisionen"] = len(resolver.kollidierte_spiele)
            for game_id in resolver.kollidierte_spiele:
                graph_reihen.pop(game_id, None)
                kickoff_backfills.pop(game_id, None)
                original = tm_vor_anreicherung.pop(game_id, None)
                if original is not None:
                    events[game_id] = original
                    summary["sofascore_spiele"] -= 1
        summary["endpunkte"] = client.endpunkte
        # Zuordnung persistieren (der Build speichert danach erneut,
        # idempotent ueber die dirty-Marke).
        resolver.save()

        # Event-Zeilen sortieren, sort-stabile event_ids vergeben, schreiben.
        event_rows: list[list[Any]] = []
        for game_id in sorted(events):
            for index, zeile in enumerate(sortiere_events(events[game_id])):
                event_rows.append(
                    [
                        game_id,
                        # Vierstelliger Suffix: die String-Sortierung der
                        # event_id traegt bis 9999 Events je Spiel.
                        f"{game_id}_{index:04d}",
                        zeile.typ,
                        zeile.periode,
                        zeile.minute,
                        zeile.minute_added,
                        zeile.karten_typ,
                        zeile.heim,
                        zeile.club_id,
                        zeile.player_id,
                        zeile.assist_player_id,
                        zeile.player_in_id,
                        zeile.quelle,
                        zeile.tor_art,
                    ]
                )
        if event_rows:
            # Arrow-Registrierung statt executemany (Muster aus
            # write_register_tables): sechsstellige Zeilenzahlen.
            events_frame = pl.DataFrame(
                event_rows,
                schema={
                    "game_id": pl.Int64,
                    "event_id": pl.Utf8,
                    "typ": pl.Utf8,
                    "periode": pl.Int64,
                    "minute": pl.Int64,
                    "minute_added": pl.Int64,
                    "karten_typ": pl.Utf8,
                    "heim": pl.Boolean,
                    "club_id": pl.Int64,
                    "player_id": pl.Int64,
                    "assist_player_id": pl.Int64,
                    "player_in_id": pl.Int64,
                    "quelle": pl.Utf8,
                    "tor_art": pl.Utf8,
                },
                orient="row",
            )
            con.register("df_game_events", events_frame.to_arrow())
            con.execute("INSERT INTO stats.game_event SELECT * FROM df_game_events")
        summary["spiele_mit_events"] = len(events)
        summary["event_zeilen"] = len(event_rows)

        # Momentum: NUR der Quell-Graph (Sofascore) — die Primaerquelle je
        # Spiel (Datenbasis sofascore_graph, Herkunft sofascore je Reihe,
        # AR-15). Der Fallback fuer Spiele ohne Graph ist schussbasiert und
        # entsteht spaeter in der Schuss-Phase (snapshot/shotmap.py): kein
        # stiller Rueckfall auf die geloeschte Event-Formel.
        momentum_rows: list[list[Any]] = []
        for game_id in sorted(graph_reihen):
            summary["momentum_reihen_graph"] += 1
            momentum_rows.extend(
                [game_id, minute, wert, DATENBASIS_GRAPH, QUELLE_SOFASCORE]
                for minute, wert in graph_reihen[game_id]
            )
        if momentum_rows:
            momentum_frame = pl.DataFrame(
                momentum_rows,
                schema={
                    "game_id": pl.Int64,
                    "minute": pl.Float64,
                    "wert": pl.Float64,
                    "datenbasis": pl.Utf8,
                    "quelle": pl.Utf8,
                },
                orient="row",
            )
            con.register("df_game_momentum", momentum_frame.to_arrow())
            con.execute(
                "INSERT INTO stats.game_momentum SELECT * FROM df_game_momentum"
            )

        summary["kickoff_backfill"] = apply_kickoff_backfill(
            con, kickoff_backfills, "Events"
        )

        if summary["verworfene_zusatzminuten"]:
            log.info(
                "Events: %d Zusatzminute(n) oberhalb der %d-Minuten-Grenze "
                "verworfen (flache Minute bleibt).",
                summary["verworfene_zusatzminuten"],
                MAX_MINUTE,
            )
        if summary["anreicherung_verworfen"]:
            log.info(
                "Events: %d Sofascore-Anreicherung(en) verworfen (weniger "
                "aufgeloeste Spieler-Links als die TM-Zeilen).",
                summary["anreicherung_verworfen"],
            )
        if summary["budget_offen"]:
            log.info(
                "Events: Request-Budget (%d) erschoepft — %d Spiel(e) bleiben "
                "fuer den naechsten Lauf.",
                budget,
                summary["budget_offen"],
            )
        log.info(
            "Events: %d Spiel(e) mit Timeline (%d Zeile(n) aus %d TM-Zeilen, "
            "%d davon Sofascore-angereichert, %d Struktur-Degradation(en)); "
            "Momentum: %d Quell-Graph(en) (primaer; %d frisch geladen, "
            "%d aus dem Cache; der schussbasierte Fallback folgt in der "
            "Schuss-Phase); %d Request(s), %d Cache-Treffer, %d wegen Budget "
            "offen.",
            summary["spiele_mit_events"],
            summary["event_zeilen"],
            summary["tm_zeilen"],
            summary["sofascore_spiele"],
            summary["sofascore_strukturfehler"],
            summary["momentum_reihen_graph"],
            summary["graph_geladen"],
            summary["graph_cache"],
            summary["requests"],
            summary["cache_treffer"],
            summary["budget_offen"],
        )
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Events: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()
