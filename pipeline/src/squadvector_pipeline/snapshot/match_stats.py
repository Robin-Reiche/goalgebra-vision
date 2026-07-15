"""Match-Statistiken-Build-Schritt (Story 2.3): Sofascore je beendetem Spiel.

Laeuft nach der Mapping-Phase und vor der Events- und Wetter-Phase (das
Wetter braucht den kickoff_utc-Backfill dieses Schritts): joint
Sofascore-Events ueber Datum plus Team-Namens-Match (rapidfuzz, Schwelle
aus ``configs/domain.yaml`` ``match_stats.fuzzy_threshold``) auf
``core.game`` und schreibt ``stats.match_stats`` je (game_id, periode) in
die Staging-DB.
Kategorien als heim/auswaerts-Spaltenpaare (Ballbesitz, Schuesse, Schuesse
aufs Tor, Ecken, Fouls, xG); NULL heisst unbekannt, nie 0 (AR-17). Die
Herkunft steht je Zeile in ``quelle``, xG traegt zusaetzlich ``xg_quelle``
— Quellen werden nie innerhalb einer Kennzahl gemischt (AR-15, Katalog
Z. 1048).

Quelle laut Datenkatalog (Abschnitt Sofascore, live verprobt): Discovery
ueber ``unique-tournament/{lid}/seasons`` plus
``unique-tournament/{lid}/season/{sid}/events/round/{r}`` (der dokumentierte
league-season-Pfad von ``read_schedule``), Statistiken ueber
``event/{id}/statistics`` (Perioden ALL/1ST/2ND). Zugriff mit curl_cffi
``impersonate='chrome'`` (Katalog-Vorgabe, plain requests -> 403), strikt
sequenziell mit ``Throttle``, cache-first unter ``DATA_DIR/raw/sofascore/``
(atomares .part->rename-Muster). Nur echte Netz-Requests zaehlen gegen das
Budget (``match_stats.request_budget``); Backfill laeuft inkrementell ueber
Builds, juengste beendete Spiele zuerst. Zielmenge (Datenparitaet
2026-07-13): ALLE beendeten Spiele der Ligen mit Sofascore-Turnier-ID
(``match_stats.tournaments`` in domain.yaml), auch ohne kickoff_utc — fuer
gematchte Spiele OHNE Anstosszeit wird kickoff_utc aus dem Sofascore-
startTimestamp nachgetragen (ESPN bleibt Primaerquelle: vorhandene Werte
werden nie ueberschrieben). Quell-Ausfall (403/5xx, Cloudflare)
ueberspringt nur das Spiel mit Logzeile und bricht nie den Build;
Unzuordenbares bleibt ohne Statistik, nie falsch zugeordnet.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from zoneinfo import ZoneInfo

import duckdb
from rapidfuzz import fuzz

from squadvector_core.text import normalize_name

from ..inventory.throttle import Throttle
from . import SnapshotError
from .zuordnung import EventResolver

log = logging.getLogger("squadvector.snapshot")

REPLACEMENTS_FILENAME = "teamname_replacements.json"

# Endpunkte laut Datenkatalog (Sofascore-Abschnitt, live verprobt).
SOFASCORE_API = "https://api.sofascore.com/api/v1"

# Die Sofascore-uniqueTournament-IDs der Register-Wettbewerbe leben seit
# der Datenparitaet 2026-07-13 als kuratiertes Mapping in domain.yaml
# (match_stats.tournaments, AR-13) und kommen validiert ueber ``config``.

# Perioden-Enum der Tabelle: Sofascore ALL/1ST/2ND -> gesamt/1hz/2hz.
PERIODEN = {"ALL": "gesamt", "1ST": "1hz", "2ND": "2hz"}
PERIODEN_REIHENFOLGE = ("gesamt", "1hz", "2hz")

# Kategorien als (Sofascore-Key, Spalten-Stamm, Ganzzahl?): nur die sechs
# AC-Kategorien, fehlende Keys bleiben NULL (nie 0).
KATEGORIEN = (
    ("ballPossession", "ballbesitz_pct", False),
    ("totalShotsOnGoal", "schuesse", True),
    ("shotsOnGoal", "schuesse_aufs_tor", True),
    ("cornerKicks", "ecken", True),
    ("fouls", "fouls", True),
    ("expectedGoals", "xg", False),
)

QUELLE = "sofascore"

# Fair-Use-Drossel: sequenziell, mindestens 1 s Abstand (NFR-2-Untergrenze,
# Katalog-Empfehlung <= 1 req/s).
MIN_INTERVAL_S = 1.0

# Tages-Bucketing der Event-Zeit: core.game.date ist ein Kalenderdatum, der
# Sofascore-startTimestamp UTC. Ein spaeter Anstoss kann in Berlin schon am
# Folgetag liegen — beide Tage gelten als Datums-Treffer.
BERLIN_TZ = ZoneInfo("Europe/Berlin")

# Plausibler Bereich fuer startTimestamp (Epoch-Sekunden 1990..2100):
# Unfug-Werte (NaN, 1e30, negativ) wuerden int()/fromtimestamp den Build
# abbrechen lassen — solche Events werden uebersprungen, nie der Build.
EPOCH_MIN = int(datetime(1990, 1, 1, tzinfo=timezone.utc).timestamp())
EPOCH_MAX = int(datetime(2100, 1, 1, tzinfo=timezone.utc).timestamp())


class FetchFehler(Exception):
    """Netz-/HTTP-Fehler eines Sofascore-Abrufs; ``status`` traegt den
    HTTP-Status (None bei Transportfehlern). Degradation, nie Abbruch."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class QuellenSperre(Exception):
    """Die Quelle sperrt (403/429) oder blockt in Serie: die Phase stoppt.

    Bewusst ein eigener Kontrollfluss und kein Rueckgabewert (Story 10.1):
    die Exception propagiert aus ``_SofascoreClient.get`` bis zur
    Phasengrenze, wird dort gefangen und in eine Bilanz uebersetzt. Ein
    Rueckgabewert koennte von einem Aufrufer versehentlich wie ein normales
    ``fehler`` behandelt werden — der Lauf liefe dann weiter und wuerde das
    Budget gegen eine Wand fahren. Der Stopp betrifft NUR diese Quelle,
    andere Phasen laufen weiter, es gibt keinen Gesamtabbruch (NFR-3).
    """

    def __init__(
        self,
        message: str,
        *,
        endpunkt: str | None = None,
        status: int | None = None,
        quelle: str = "sofascore",
    ) -> None:
        super().__init__(message)
        self.endpunkt = endpunkt
        self.status = status
        self.quelle = quelle


def strip_felder(payload: Any, felder: frozenset[str]) -> tuple[Any, int]:
    """Entfernt die genannten Schluessel rekursiv; liefert (Payload, Anzahl).

    Gesundheitsbezogene Felder liegen in Sofascore-Payloads verschachtelt
    (``lineups``: ``home.missingPlayers``): der Strip greift auf JEDER Ebene,
    nie nur auf der obersten. Konfiguriert wird er ueber ``cache.strip_fields``
    in configs/domain.yaml, verankert ist er im Quell-Client — nicht am
    Aufrufer, der ihn vergessen koennte (Art. 9 DSGVO).
    """
    if isinstance(payload, dict):
        entfernt = 0
        sauber: dict[str, Any] = {}
        for key, value in payload.items():
            if key in felder:
                entfernt += 1
                continue
            bereinigt, anzahl = strip_felder(value, felder)
            entfernt += anzahl
            sauber[key] = bereinigt
        return sauber, entfernt
    if isinstance(payload, list):
        entfernt = 0
        elemente: list[Any] = []
        for element in payload:
            bereinigt, anzahl = strip_felder(element, felder)
            entfernt += anzahl
            elemente.append(bereinigt)
        return elemente, entfernt
    return payload, 0


# Allow-List der bekannten Cache-Endpunkte (Praefix der Cache-Datei). Sie ist
# die einzige Quelle dafuer, was im Rohbestand eine Endpunkt-Antwort ist: eine
# reine Praefix-Heuristik machte aus ``event_map.json`` (die Zuordnung, die die
# Pipeline SELBST schreibt) den "Endpunkt" event — und damit einen Datenstand,
# den keine Quelle je geliefert hat. ``lineups`` gehoert dazu, weil der
# Art.-9-Strip (cache.strip_fields) darauf zeigt, auch wenn der Abruf erst
# Story 10.2 bringt.
SOFASCORE_ENDPUNKTE = frozenset(
    {"seasons", "events", "statistics", "graph", "incidents", "lineups", "shotmap"}
)

# Pflichtfeld je Endpunkt (Vertrag der Validatoren unten): ein Strip-Feld, das
# hier steht, wuerde jede Cache-Datei beim Lesen ungueltig machen — der Cache
# traefe nie mehr, jeder Lauf holte dieselbe Datei erneut (siehe
# validate_cache_config).
ENDPUNKT_PFLICHTFELD = {
    "seasons": "seasons",
    "events": "events",
    "statistics": "statistics",
    "graph": "graphPoints",
    "incidents": "incidents",
    "shotmap": "shotmap",
}


def endpunkt_name(cache_name: str) -> str | None:
    """Endpunkt aus dem Cache-Dateinamen: 'statistics_111.json' -> 'statistics'.

    None fuer alles, was kein bekannter Endpunkt ist (``event_map.json``,
    fremde Dateien): so zaehlt nichts als Endpunkt, das keiner ist.
    """
    praefix = cache_name.split("_", 1)[0].split(".", 1)[0]
    return praefix if praefix in SOFASCORE_ENDPUNKTE else None


def validate_sofascore_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die sofascore-Sektion (Backfill, Sperren, Fenster; AR-13).

    Die Fenster-Ligen werden gegen ``match_stats.tournaments`` geprueft, NICHT
    gegen ``mapping.register.competitions``: nur die Ligen mit Sofascore-
    Turnier-ID haben ueberhaupt eine Quelle. Eine L2-Stufe im Fenster wuerde
    das Vollstaendigkeits-Gate sonst dauerhaft rot faerben.
    """

    def _fail(message: str) -> SnapshotError:
        return SnapshotError(f"configs/domain.yaml: {message}")

    section = domain.get("sofascore")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'sofascore' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k not in ("backfill", "lineups", "shotmap"))
    if unknown:
        raise _fail(
            f"sofascore.{unknown[0]} ist unbekannt. Erlaubt: backfill, lineups, shotmap."
        )
    backfill = section.get("backfill")
    if not isinstance(backfill, dict):
        raise _fail("sofascore.backfill fehlt oder ist kein Mapping.")
    allowed = {
        "request_budget",
        "throttle_seconds",
        "abort_on_status",
        "max_fehler_serie",
        "fenster",
    }
    unknown = sorted(str(k) for k in backfill if k not in allowed)
    if unknown:
        raise _fail(
            f"sofascore.backfill.{unknown[0]} ist unbekannt. "
            f"Erlaubt: {', '.join(sorted(allowed))}."
        )
    budget = backfill.get("request_budget")
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
        raise _fail("sofascore.backfill.request_budget muss eine Ganzzahl >= 0 sein.")
    throttle = backfill.get("throttle_seconds")
    if (
        not isinstance(throttle, (int, float))
        or isinstance(throttle, bool)
        or throttle < MIN_INTERVAL_S
    ):
        raise _fail(
            "sofascore.backfill.throttle_seconds muss eine Zahl >= "
            f"{MIN_INTERVAL_S} sein (Fair-Use-Untergrenze, NFR-2)."
        )
    abort = backfill.get("abort_on_status")
    if (
        not isinstance(abort, list)
        or not abort
        or not all(
            isinstance(code, int) and not isinstance(code, bool) and 100 <= code <= 599
            for code in abort
        )
    ):
        raise _fail(
            "sofascore.backfill.abort_on_status muss eine nicht-leere Liste von "
            "HTTP-Statuscodes sein (z. B. [403, 429])."
        )
    serie = backfill.get("max_fehler_serie")
    if not isinstance(serie, int) or isinstance(serie, bool) or serie < 1:
        raise _fail("sofascore.backfill.max_fehler_serie muss eine Ganzzahl >= 1 sein.")
    fenster = backfill.get("fenster")
    if not isinstance(fenster, list):
        raise _fail(
            "sofascore.backfill.fenster muss eine (moeglicherweise leere) Liste "
            "von Stufen sein (je Stufe: ligen, saisons)."
        )
    tournaments = {str(c) for c in (domain.get("match_stats") or {}).get("tournaments", {})}
    if fenster and not tournaments:
        # Der leere Fall gehoert zum Fehler, nicht zum Uebersprung: ohne
        # Turnier-Mapping ist KEINE Fenster-Liga pruefbar, und eine Liga ohne
        # Quelle im Fenster faerbt das Vollstaendigkeits-Gate dauerhaft rot.
        raise _fail(
            "sofascore.backfill.fenster ist gesetzt, aber match_stats.tournaments "
            "ist leer oder fehlt — die Fenster-Ligen sind gegen nichts pruefbar."
        )
    for index, stufe in enumerate(fenster):
        context = f"sofascore.backfill.fenster[{index}]"
        if not isinstance(stufe, dict):
            raise _fail(f"{context}: erwartet ein Mapping mit ligen und saisons.")
        unknown = sorted(str(k) for k in stufe if k not in ("ligen", "saisons"))
        if unknown:
            raise _fail(f"{context}.{unknown[0]} ist unbekannt. Erlaubt: ligen, saisons.")
        ligen = stufe.get("ligen")
        if (
            not isinstance(ligen, list)
            or not ligen
            or not all(isinstance(c, str) and c.strip() for c in ligen)
        ):
            raise _fail(f"{context}.ligen muss eine nicht-leere Liste von Codes sein.")
        ohne_quelle = sorted(set(ligen) - tournaments)
        if ohne_quelle:
            raise _fail(
                f"{context}.ligen enthaelt Ligen ohne Sofascore-Turnier-ID "
                f"(match_stats.tournaments): {', '.join(ohne_quelle)}. "
                "Fuer sie gibt es keine Quelle, der Backfill kann sie nicht "
                "fuellen und der Vollstaendigkeits-Check bliebe dauerhaft rot."
            )
        saisons = stufe.get("saisons")
        if (
            not isinstance(saisons, list)
            or not saisons
            or not all(
                isinstance(s, int) and not isinstance(s, bool) and 1990 <= s <= 2100
                for s in saisons
            )
        ):
            raise _fail(
                f"{context}.saisons muss eine nicht-leere Liste von Startjahren "
                "sein (z. B. [2023, 2024])."
            )
    # lineups: Tagesbudget der In-Build-Spieler-Statistik-Phase (Story 10.2),
    # getrennt vom Backfill-Budget (NFR-7). Optional, aber wenn gesetzt gelten
    # dieselben Grenzen wie fuer den Backfill (Budget >= 0, Drossel >= NFR-2).
    lineups = section.get("lineups")
    if lineups is not None:
        if not isinstance(lineups, dict):
            raise _fail("sofascore.lineups fehlt oder ist kein Mapping.")
        unknown = sorted(str(k) for k in lineups if k not in ("request_budget", "throttle_seconds"))
        if unknown:
            raise _fail(
                f"sofascore.lineups.{unknown[0]} ist unbekannt. "
                "Erlaubt: request_budget, throttle_seconds."
            )
        budget = lineups.get("request_budget")
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            raise _fail("sofascore.lineups.request_budget muss eine Ganzzahl >= 0 sein.")
        throttle = lineups.get("throttle_seconds")
        if (
            not isinstance(throttle, (int, float))
            or isinstance(throttle, bool)
            or throttle < MIN_INTERVAL_S
        ):
            raise _fail(
                "sofascore.lineups.throttle_seconds muss eine Zahl >= "
                f"{MIN_INTERVAL_S} sein (Fair-Use-Untergrenze, NFR-2)."
            )
    # shotmap: Tagesbudget der In-Build-Schussdaten-Phase (Story 10.3), getrennt
    # vom Backfill-Budget (NFR-7). Dieselben Grenzen wie fuer lineups.
    shotmap = section.get("shotmap")
    if shotmap is not None:
        if not isinstance(shotmap, dict):
            raise _fail("sofascore.shotmap fehlt oder ist kein Mapping.")
        unknown = sorted(str(k) for k in shotmap if k not in ("request_budget", "throttle_seconds"))
        if unknown:
            raise _fail(
                f"sofascore.shotmap.{unknown[0]} ist unbekannt. "
                "Erlaubt: request_budget, throttle_seconds."
            )
        budget = shotmap.get("request_budget")
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
            raise _fail("sofascore.shotmap.request_budget muss eine Ganzzahl >= 0 sein.")
        throttle = shotmap.get("throttle_seconds")
        if (
            not isinstance(throttle, (int, float))
            or isinstance(throttle, bool)
            or throttle < MIN_INTERVAL_S
        ):
            raise _fail(
                "sofascore.shotmap.throttle_seconds muss eine Zahl >= "
                f"{MIN_INTERVAL_S} sein (Fair-Use-Untergrenze, NFR-2)."
            )
    return section


def fenster_kombinationen(fenster: list[Any]) -> set[tuple[str, int]]:
    """Alle (Liga, Saison)-Kombinationen der Fenster-Stufen."""
    kombis: set[tuple[str, int]] = set()
    for stufe in fenster or []:
        for liga in stufe.get("ligen", []):
            for saison in stufe.get("saisons", []):
                kombis.add((str(liga), int(saison)))
    return kombis


def validate_cache_config(domain: dict[str, Any]) -> dict[str, list[str]]:
    """Validiert cache.strip_fields (Endpunkt -> Feldliste, Art. 9 DSGVO)."""

    def _fail(message: str) -> SnapshotError:
        return SnapshotError(f"configs/domain.yaml: {message}")

    section = domain.get("cache")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'cache' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k != "strip_fields")
    if unknown:
        raise _fail(f"cache.{unknown[0]} ist unbekannt. Erlaubt: strip_fields.")
    strip = section.get("strip_fields")
    if not isinstance(strip, dict):
        raise _fail(
            "cache.strip_fields muss ein Mapping Endpunkt -> Feldliste sein "
            "(z. B. lineups: [missingPlayers])."
        )
    for endpunkt, felder in strip.items():
        if not isinstance(endpunkt, str) or not endpunkt.strip():
            raise _fail(f"cache.strip_fields: {endpunkt!r} ist kein Endpunkt-Name.")
        if (
            not isinstance(felder, list)
            or not felder
            or not all(isinstance(f, str) and f.strip() for f in felder)
        ):
            raise _fail(
                f"cache.strip_fields.{endpunkt} muss eine nicht-leere Liste von "
                "Feldnamen sein."
            )
        # Ein Strip-Feld, das der Endpunkt-Validator als Pflichtfeld prueft,
        # machte jede Cache-Datei beim Lesen ungueltig: der Cache traefe nie
        # mehr, jeder Lauf holte dieselbe Datei erneut (Budget-Leck).
        pflicht = ENDPUNKT_PFLICHTFELD.get(endpunkt)
        if pflicht is not None and pflicht in {str(f) for f in felder}:
            raise _fail(
                f"cache.strip_fields.{endpunkt} enthaelt das Pflichtfeld "
                f"'{pflicht}' des Endpunkt-Validators: der Strip machte jede "
                "Cache-Datei ungueltig, der Cache traefe nie mehr."
            )
    return {str(k): [str(f) for f in v] for k, v in strip.items()}


def validate_match_stats_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die match_stats-Sektion (AR-13), analog zu dq/mapping."""

    def _fail(message: str) -> SnapshotError:
        return SnapshotError(f"configs/domain.yaml: {message}")

    section = domain.get("match_stats")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'match_stats' fehlt oder ist kein Mapping.")
    unknown = sorted(
        str(k)
        for k in section
        if k not in ("request_budget", "fuzzy_threshold", "tournaments")
    )
    if unknown:
        raise _fail(
            f"match_stats.{unknown[0]} ist unbekannt. "
            "Erlaubt: request_budget, fuzzy_threshold, tournaments."
        )
    budget = section.get("request_budget")
    if not isinstance(budget, int) or isinstance(budget, bool) or budget < 0:
        raise _fail("match_stats.request_budget muss eine Ganzzahl >= 0 sein.")
    threshold = section.get("fuzzy_threshold")
    if (
        not isinstance(threshold, (int, float))
        or isinstance(threshold, bool)
        or not 0 <= threshold <= 1
    ):
        raise _fail("match_stats.fuzzy_threshold muss eine Zahl zwischen 0 und 1 sein.")
    # Kuratierte Sofascore-Turnier-IDs (Datenparitaet 2026-07-13): Mapping
    # Wettbewerbs-Code -> uniqueTournament-ID. Codes muessen im Register-
    # Scope liegen (Tippfehler-Schutz wie competitions.display_order),
    # IDs sind positive Ganzzahlen.
    tournaments = section.get("tournaments")
    if not isinstance(tournaments, dict) or not tournaments:
        raise _fail(
            "match_stats.tournaments muss ein nicht-leeres Mapping "
            "Wettbewerbs-Code -> Sofascore-Turnier-ID sein."
        )
    for code, tournament_id in tournaments.items():
        if not isinstance(code, str) or not code.strip():
            raise _fail(
                f"match_stats.tournaments: Schluessel {code!r} ist kein "
                "Wettbewerbs-Code (String)."
            )
        if (
            not isinstance(tournament_id, int)
            or isinstance(tournament_id, bool)
            or tournament_id < 1
        ):
            raise _fail(
                f"match_stats.tournaments.{code} muss eine positive "
                "Ganzzahl (Sofascore-uniqueTournament-ID) sein."
            )
    register = domain.get("mapping", {}).get("register", {})
    register_codes = {str(c) for c in register.get("competitions", [])}
    if register_codes:
        outside = sorted(set(tournaments) - register_codes)
        if outside:
            raise _fail(
                f"match_stats.tournaments enthaelt Codes ausserhalb von "
                f"mapping.register.competitions: {', '.join(outside)}."
            )
    return section


def validate_statistik_kategorien_config(domain: dict[str, Any]) -> list[dict[str, Any]]:
    """Validiert statistik_kategorien und liefert den normierten Katalog (AR-13).

    Der Katalog speist die Lang-Tabelle stats.match_stats_kategorie und traegt
    je Kategorie ihre Anzeige-Gruppe plus Reihenfolge. Rueckgabe ist eine Liste
    in Config-Reihenfolge mit aufgeloester gruppe_reihenfolge und globaler
    reihenfolge, so wie parse_statistik_kategorie_rows und der Build sie
    brauchen. NULL heisst unbekannt: fehlt der Abschnitt, ist das ein
    Config-Fehler (kein stiller Leer-Fall), damit ein Tippfehler nicht die
    volle Statistik verschwinden laesst.
    """

    def _fail(message: str) -> SnapshotError:
        return SnapshotError(f"configs/domain.yaml: {message}")

    section = domain.get("statistik_kategorien")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'statistik_kategorien' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k not in ("gruppen", "kategorien"))
    if unknown:
        raise _fail(
            f"statistik_kategorien.{unknown[0]} ist unbekannt. "
            "Erlaubt: gruppen, kategorien."
        )
    gruppen = section.get("gruppen")
    if (
        not isinstance(gruppen, list)
        or not gruppen
        or not all(isinstance(g, str) and g.strip() for g in gruppen)
    ):
        raise _fail(
            "statistik_kategorien.gruppen muss eine nicht-leere Liste von "
            "Gruppen-Namen (Strings) sein."
        )
    if len(set(gruppen)) != len(gruppen):
        raise _fail("statistik_kategorien.gruppen enthaelt doppelte Gruppen-Namen.")
    gruppe_index = {name: index for index, name in enumerate(gruppen)}
    kategorien = section.get("kategorien")
    if not isinstance(kategorien, list) or not kategorien:
        raise _fail(
            "statistik_kategorien.kategorien muss eine nicht-leere Liste von "
            "Kategorie-Eintraegen sein."
        )
    katalog: list[dict[str, Any]] = []
    gesehene_keys: set[str] = set()
    for index, eintrag in enumerate(kategorien):
        context = f"statistik_kategorien.kategorien[{index}]"
        if not isinstance(eintrag, dict):
            raise _fail(f"{context}: erwartet ein Mapping (key, name, gruppe, ganzzahl).")
        unknown = sorted(
            str(k) for k in eintrag if k not in ("key", "name", "gruppe", "ganzzahl", "einheit")
        )
        if unknown:
            raise _fail(
                f"{context}.{unknown[0]} ist unbekannt. "
                "Erlaubt: key, name, gruppe, ganzzahl, einheit."
            )
        key = eintrag.get("key")
        if not isinstance(key, str) or not key.strip():
            raise _fail(f"{context}.key muss ein nicht-leerer Sofascore-Key sein.")
        if key in gesehene_keys:
            raise _fail(f"{context}.key '{key}' ist doppelt — jeder Key genau einmal.")
        gesehene_keys.add(key)
        name = eintrag.get("name")
        if not isinstance(name, str) or not name.strip():
            raise _fail(f"{context}.name muss ein nicht-leerer deutscher Stamm sein.")
        gruppe = eintrag.get("gruppe")
        if gruppe not in gruppe_index:
            raise _fail(
                f"{context}.gruppe '{gruppe}' ist keine der in "
                f"statistik_kategorien.gruppen gelisteten Gruppen."
            )
        ganzzahl = eintrag.get("ganzzahl")
        if not isinstance(ganzzahl, bool):
            raise _fail(f"{context}.ganzzahl muss true oder false sein.")
        einheit = eintrag.get("einheit")
        if einheit is not None and (not isinstance(einheit, str) or not einheit.strip()):
            raise _fail(f"{context}.einheit muss ein nicht-leerer String sein (oder fehlen).")
        katalog.append(
            {
                "key": key,
                "name": name,
                "gruppe": gruppe,
                "gruppe_reihenfolge": gruppe_index[gruppe],
                "einheit": einheit,
                "ganzzahl": ganzzahl,
                "reihenfolge": index,
            }
        )
    return katalog


def validate_bild_templates_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert bild_templates (Hotlink-Vorlagen fuer Foto/Wappen, AR-12).

    Die Vorlagen stehen genau einmal in der Config, kein Bild-Host im
    Frontend. {id} ist Pflicht (die Quell-ID), beim Wappen zusaetzlich
    {groesse}. aktiv schaltet beide Hotlinks ab (Degradation auf Fallback).
    """

    def _fail(message: str) -> SnapshotError:
        return SnapshotError(f"configs/domain.yaml: {message}")

    section = domain.get("bild_templates")
    if not isinstance(section, dict):
        raise _fail("Abschnitt 'bild_templates' fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in section if k not in ("aktiv", "spielerfoto", "wappen"))
    if unknown:
        raise _fail(
            f"bild_templates.{unknown[0]} ist unbekannt. "
            "Erlaubt: aktiv, spielerfoto, wappen."
        )
    aktiv = section.get("aktiv")
    if not isinstance(aktiv, bool):
        raise _fail("bild_templates.aktiv muss true oder false sein.")
    for feld, pflicht in (("spielerfoto", ("{id}",)), ("wappen", ("{id}", "{groesse}"))):
        wert = section.get(feld)
        if not isinstance(wert, str) or not wert.strip():
            raise _fail(f"bild_templates.{feld} muss eine nicht-leere URL-Vorlage sein.")
        fehlend = [platzhalter for platzhalter in pflicht if platzhalter not in wert]
        if fehlend:
            raise _fail(
                f"bild_templates.{feld} muss die Platzhalter {', '.join(pflicht)} "
                f"enthalten (fehlt: {', '.join(fehlend)})."
            )
    return section


def load_teamname_replacements(path: Path) -> dict[str, str]:
    """Laedt configs/teamname_replacements.json (Quell-Name -> kanonischer Name).

    Eine fehlende Datei ist der definierte leere Fall ({}); eine vorhandene,
    aber kaputte Datei ist ein Config-Fehler und bricht den Build ab —
    analog zur Geocode-Validierung der Wetter-Phase.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise SnapshotError(
            f"configs/{REPLACEMENTS_FILENAME} ist nicht lesbar ({path}): {exc}"
        ) from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SnapshotError(
            f"configs/{REPLACEMENTS_FILENAME} ist kein gueltiges JSON: {exc}"
        ) from exc
    if not isinstance(data, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in data.items()
    ):
        raise SnapshotError(
            f"configs/{REPLACEMENTS_FILENAME}: erwartet ein Mapping "
            "Quell-Teamname -> kanonischer Teamname (String -> String)."
        )
    return data


def _fetch_json(url: str) -> Any:
    """Ein GET ueber curl_cffi (impersonate='chrome', Katalog-Vorgabe).

    Import erst hier: die Tests injizieren ``fetch_json`` und brauchen
    curl_cffi nicht; jeder Fehler wird zum FetchFehler (Degradation).
    """
    from curl_cffi import requests as curl_requests

    try:
        response = curl_requests.get(url, impersonate="chrome", timeout=60)
    except Exception as exc:  # curl_cffi wirft eigene Fehlerklassen
        raise FetchFehler(f"Transportfehler: {exc}") from exc
    if response.status_code != 200:
        raise FetchFehler(f"HTTP {response.status_code}", status=response.status_code)
    try:
        return response.json()
    except ValueError as exc:
        # Cloudflare-Challenge-Seiten kommen als HTML statt JSON.
        raise FetchFehler(f"Antwort ist kein JSON: {exc}") from exc


def _cache_path(data_dir: Path, name: str) -> Path:
    return data_dir / "raw" / "sofascore" / name


def _write_cache(path: Path, payload: Any) -> None:
    """Atomares Schreiben (.part -> rename), Muster aus weather.py.

    Schreibfehler degradieren nur den Cache: der Build laeuft mit der
    frischen Antwort weiter, der naechste Lauf holt neu.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(path.suffix + ".part")
        part.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        part.rename(path)
    except OSError as exc:
        log.warning(
            "Match-Stats: Cache-Datei %s liess sich nicht schreiben (%s) — "
            "Build laeuft ohne Cache-Eintrag weiter.",
            path,
            exc,
        )


def _read_cache(path: Path) -> Any | None:
    """Cache-Datei lesen; kaputte Dateien zaehlen als Miss (Neuabruf)."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        log.warning(
            "Match-Stats: Cache-Datei %s ist nicht lesbar — wird neu geholt.", path
        )
        return None


def _as_number(value: Any) -> float | None:
    """Werte tolerant nach float; alles Unplausible bleibt NULL (unbekannt)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _as_count(value: Any) -> int | None:
    """Zaehl-Kategorien: nur ganzzahlige Werte >= 0, sonst NULL (nie 0 raten)."""
    number = _as_number(value)
    if number is None or not number.is_integer() or number < 0:
        return None
    return int(number)


# Plausible Wertebereiche je Kategorie (Spalten-Stamm): Prozente 0..100,
# xG 0..20. Ausserhalb liegende Werte werden NULL (unbekannt), nie 0.
WERTE_GRENZEN: dict[str, tuple[float, float]] = {
    "ballbesitz_pct": (0.0, 100.0),
    "xg": (0.0, 20.0),
}


def _begrenzt(wert: float | int | None, stem: str) -> float | int | None:
    """Wert gegen den plausiblen Bereich seiner Kategorie pruefen."""
    grenzen = WERTE_GRENZEN.get(stem)
    if (
        wert is not None
        and grenzen is not None
        and not grenzen[0] <= wert <= grenzen[1]
    ):
        return None
    return wert


def _begrenzt_bereich(
    wert: float | int | None, minimum: float, maximum: float
) -> float | int | None:
    """Wert gegen ein explizites Intervall pruefen; ausserhalb -> NULL (nie 0)."""
    if wert is not None and not minimum <= wert <= maximum:
        return None
    return wert


def _season_year_code(season: int) -> str:
    """TM-Startjahr 2024 -> Sofascore-year '24/25' (europaeische Ligen)."""
    return f"{season % 100:02d}/{(season + 1) % 100:02d}"


# Nur echte Spieltags-Label ("33. Matchday", "33. Spieltag", "33") tragen
# eine Rundennummer; benannte Sonderrunden ("Relegation 1st leg", "Final")
# haben keinen events/round-Discovery-Pfad und bleiben ohne Statistik.
_ROUND_LABEL = re.compile(r"^\s*(\d+)(?:\.\s*(?:Matchday|Spieltag))?\s*$")


def _round_number(round_label: Any) -> int | None:
    """'33. Matchday' -> 33; nur echte Spieltags-Label, sonst None."""
    if round_label is None:
        return None
    match = _ROUND_LABEL.match(str(round_label))
    return int(match.group(1)) if match else None


def _resolve_season_id(payload: Any, season: int) -> int | None:
    """Sofascore-season_id zum TM-Startjahr aus der seasons-Antwort.

    None bei fehlendem Jahr; strukturelle Abweichung behandelt der Aufrufer
    ueber den Validator (_valid_seasons).
    """
    code = _season_year_code(season)
    for entry in payload.get("seasons", []):
        if not isinstance(entry, dict):
            continue
        year = entry.get("year")
        season_id = entry.get("id")
        if year in (code, str(season)) and isinstance(season_id, int):
            return season_id
    return None


def _valid_seasons(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("seasons"), list)


def _valid_events(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("events"), list)


def _valid_statistics(payload: Any) -> bool:
    return isinstance(payload, dict) and isinstance(payload.get("statistics"), list)


def _valid_shotmap(payload: Any) -> bool:
    """Vertrag des shotmap-Endpoints (Katalog): top-level ``shotmap``-Liste.

    Fuer Spiele ohne Schuss-Coverage (alte Saison ohne Shotmap) liefert
    Sofascore ``{'error': ...}`` statt Daten: das faellt hier durch, der Client
    behandelt es als Struktur-/Leer-Fall (das Spiel bleibt ohne Schuss-Zeilen).
    """
    return isinstance(payload, dict) and isinstance(payload.get("shotmap"), list)


def _ist_quell_leer(payload: Any) -> bool:
    """HTTP 200 mit einem ``{'error': ...}``-Envelope statt echtem Inhalt.

    Sofascore liefert das fuer Events ohne Coverage (z. B. lineups ohne
    Aufstellung, Katalog): strukturell KEIN Inhalt. Der Client behandelt es
    generisch wie einen 404 (Negativ-Marker, Skip), nicht wie einen Struktur-
    Fehler — sonst wuerde jedes No-Coverage-Spiel in jedem Lauf neu geholt
    (Budget-Leck) und max_fehler_serie solcher Spiele eine falsche Sperre
    werfen. Kein echter Endpunkt-Payload traegt einen top-level 'error'-Key.
    """
    return isinstance(payload, dict) and "error" in payload


@dataclass(frozen=True)
class _TargetGame:
    """Ein beendetes Kickoff-Spiel, das eine Statistik-Zeile bekommen soll."""

    game_id: int
    competition_id: str
    season: int
    round_number: int
    date: date
    home_name: str
    away_name: str


def _name_similarity(a: str, b: str, replacements: dict[str, str]) -> float:
    """Namens-Aehnlichkeit [0,1]: Replacements zuerst, dann rapidfuzz
    token_sort_ratio auf normalisierten Namen (Muster der Mapping-Engine)."""
    a = replacements.get(a, a)
    b = replacements.get(b, b)
    na = normalize_name(a)
    nb = normalize_name(b)
    if not na or not nb:
        return 0.0
    return fuzz.token_sort_ratio(na, nb) / 100.0


def _event_dates(start_timestamp: int) -> tuple[date, date]:
    """(UTC-Datum, Berlin-Datum) eines Sofascore-startTimestamp."""
    moment = datetime.fromtimestamp(start_timestamp, tz=timezone.utc)
    return moment.date(), moment.astimezone(BERLIN_TZ).date()


def match_event_scored(
    game: _TargetGame,
    events: list[Any],
    threshold: float,
    replacements: dict[str, str],
) -> tuple[dict[str, Any], float] | None:
    """Wie ``match_event``, liefert zusaetzlich den erreichten Score.

    Der Score wird bis in ``core.source_map_game`` durchgereicht und nie auf
    NULL gesetzt: sonst waere eine Grenzwert-Zuordnung im Bericht nicht mehr
    von einem exakten Treffer zu unterscheiden.
    """
    candidates: list[tuple[float, int, dict[str, Any]]] = []
    for event in events:
        if not isinstance(event, dict):
            continue
        event_id = event.get("id")
        start = event.get("startTimestamp")
        home = (event.get("homeTeam") or {}).get("name")
        away = (event.get("awayTeam") or {}).get("name")
        if (
            not isinstance(event_id, int)
            or not isinstance(start, (int, float))
            or isinstance(start, bool)
            or not isinstance(home, str)
            or not isinstance(away, str)
        ):
            continue
        if not EPOCH_MIN <= start <= EPOCH_MAX:
            # Unplausibler startTimestamp (NaN faellt hier ebenfalls durch):
            # Event ueberspringen statt den Build abbrechen.
            log.debug(
                "Match-Stats: Event %d mit unplausiblem startTimestamp %r "
                "uebersprungen.",
                event_id,
                start,
            )
            continue
        if game.date not in _event_dates(int(start)):
            continue
        score = min(
            _name_similarity(game.home_name, home, replacements),
            _name_similarity(game.away_name, away, replacements),
        )
        if score >= threshold:
            candidates.append((score, event_id, event))
    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1]))
    # Beinahe-Gleichstand (Float-Toleranz 1e-6) zaehlt wie exakter
    # Gleichstand: mehrdeutig, kein stiller Zuschlag an den ID-kleineren.
    if len(candidates) > 1 and candidates[0][0] - candidates[1][0] <= 1e-6:
        return None
    return candidates[0][2], candidates[0][0]


def match_event(
    game: _TargetGame,
    events: list[Any],
    threshold: float,
    replacements: dict[str, str],
) -> dict[str, Any] | None:
    """Das Sofascore-Event zum Spiel: Datum plus beidseitiger Namens-Match.

    Konservativ: der Score ist das Minimum beider Team-Aehnlichkeiten,
    unter der Schwelle oder bei Gleichstand zweier Kandidaten bleibt das
    Spiel unzugeordnet — nie eine falsche game_id.
    """
    treffer = match_event_scored(game, events, threshold, replacements)
    return None if treffer is None else treffer[0]


def _event_by_id(events: list[Any], event_id: int) -> dict[str, Any] | None:
    for event in events:
        if isinstance(event, dict) and event.get("id") == event_id:
            return event
    return None


def resolve_event(
    resolver: EventResolver,
    game: _TargetGame,
    events: list[Any],
    threshold: float,
    replacements: dict[str, str],
) -> tuple[int | None, dict[str, Any] | None]:
    """(event_id, Event-Payload) — persistierte Zuordnung zuerst, sonst Fuzzy.

    Der Resolver ist zwischen Match-Stats-, Events- und Backfill-Phase geteilt:
    es gibt genau eine Fuzzy-Runde je Spiel und Lauf, und ein Folge-Lauf mit
    vollstaendiger Zuordnung fuzzt gar nicht mehr. Das Event-Payload kann None
    sein, wenn die persistierte Zuordnung im Runden-Payload nicht auffindbar
    ist — die event_id reicht fuer die Payload-Endpunkte, nur der
    kickoff-Backfill entfaellt dann.
    """
    if resolver.kollidiert(game.game_id):
        return None, None
    bekannt = resolver.zugeordnet(game.game_id)
    if bekannt is not None:
        return bekannt.event_id, _event_by_id(events, bekannt.event_id)
    resolver.zaehle_fuzzy()
    treffer = match_event_scored(game, events, threshold, replacements)
    if treffer is None:
        return None, None
    event, score = treffer
    try:
        event_id = int(event["id"])
    except (KeyError, TypeError, ValueError):
        # Gematchtes Event ohne numerische id: Spiel ueberspringen, nie den
        # Build abbrechen.
        return None, None
    if not resolver.merke_zuordnung(game.game_id, event_id, score):
        return None, None  # Kollision: beide Spiele bleiben unmatched
    return event_id, event


def event_start_timestamp(event: dict[str, Any]) -> int | None:
    """Validierter ``startTimestamp`` eines gematchten Events, sonst None.

    Derselbe Plausibilitaets-Guard wie in ``match_event`` (Epoch-Sekunden
    1990..2100): Unfug-Werte liefern None statt eine falsche Anstosszeit.
    """
    start = event.get("startTimestamp")
    if isinstance(start, bool) or not isinstance(start, (int, float)):
        return None
    if not EPOCH_MIN <= start <= EPOCH_MAX:
        return None
    return int(start)


def apply_kickoff_backfill(
    con: "duckdb.DuckDBPyConnection",
    backfills: dict[int, tuple[str, int]],
    label: str,
) -> int:
    """Traegt Sofascore-Anstosszeiten fuer Spiele OHNE kickoff_utc nach.

    ``backfills``: game_id -> (competition_id, startTimestamp). Design-
    Entscheidung (Datenparitaet 2026-07-13): ESPN bleibt die Primaerquelle
    der Anstosszeit — der Backfill greift nur fuer Spiele, deren
    kickoff_utc NULL ist, und das WHERE haertet das zusaetzlich ab (nie
    einen vorhandenen Wert ueberschreiben). Bewusst KEINE eigene
    kickoff_quelle-Spalte: der Anwendungsfall braucht nur die Zeit, die
    Herkunft steht als Zaehler je Liga im Log.
    """
    if not backfills:
        return 0
    rows = [
        [
            datetime.fromtimestamp(start, tz=timezone.utc).replace(tzinfo=None),
            game_id,
        ]
        for game_id, (_, start) in sorted(backfills.items())
    ]
    con.executemany(
        "UPDATE core.game SET kickoff_utc = ? "
        "WHERE game_id = ? AND kickoff_utc IS NULL",
        rows,
    )
    je_liga: dict[str, int] = {}
    for comp, _ in backfills.values():
        je_liga[comp] = je_liga.get(comp, 0) + 1
    log.info(
        "%s: kickoff_utc fuer %d Spiel(e) aus dem Sofascore-startTimestamp "
        "nachgetragen (%s); vorhandene ESPN-Anstosszeiten bleiben unberuehrt.",
        label,
        len(backfills),
        ", ".join(f"{comp} ({n})" for comp, n in sorted(je_liga.items())),
    )
    return len(backfills)


def parse_statistics_rows(payload: Any, game_id: int) -> list[list[Any]]:
    """stats.match_stats-Zeilen aus einer statistics-Antwort.

    Struktur laut Katalog: statistics[] mit period (ALL/1ST/2ND) und
    groups[].statisticsItems[] (key, homeValue/awayValue numerisch).
    Fehlende Kategorien und Perioden bleiben weg bzw. NULL, nie 0 (AR-17);
    unbekannte Perioden und fremde Keys werden ignoriert.
    """
    rows: list[list[Any]] = []
    gesehene_perioden: set[str] = set()
    for period_block in payload.get("statistics", []):
        if not isinstance(period_block, dict):
            continue
        periode = PERIODEN.get(period_block.get("period"))
        if periode is None:
            continue
        if periode in gesehene_perioden:
            # Doppelte Perioden-Bloecke im Payload wuerden doppelte
            # (game_id, periode)-Zeilen erzeugen und das kritische DQ-Gate
            # ausloesen: der erste Block mit Werten gewinnt.
            log.debug(
                "Match-Stats: doppelter Perioden-Block %s fuer Spiel %d "
                "ignoriert (erster gewinnt).",
                periode,
                game_id,
            )
            continue
        values: dict[str, Any] = {}
        groups = period_block.get("groups")
        if not isinstance(groups, list):
            continue
        for group in groups:
            if not isinstance(group, dict):
                continue
            items = group.get("statisticsItems")
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                for key, stem, ganzzahl in KATEGORIEN:
                    if item.get("key") != key:
                        continue
                    caster = _as_count if ganzzahl else _as_number
                    # Wertebereichs-Grenzen: Unplausibles wird NULL, nie 0.
                    heim = _begrenzt(caster(item.get("homeValue")), stem)
                    auswaerts = _begrenzt(caster(item.get("awayValue")), stem)
                    if heim is not None or auswaerts is not None:
                        # Erster Treffer je Kategorie gewinnt: doppelte Keys
                        # ueber Gruppen hinweg ueberschreiben nichts.
                        values.setdefault(stem, (heim, auswaerts))
        if not values:
            continue  # Periode ohne einen einzigen Wert: keine Zeile, nie 0
        gesehene_perioden.add(periode)
        row: list[Any] = [game_id, periode]
        for _, stem, _ in KATEGORIEN:
            heim, auswaerts = values.get(stem, (None, None))
            row.extend([heim, auswaerts])
        xg_heim, xg_auswaerts = values.get("xg", (None, None))
        # xG-Herkunft nur bei vorhandenem xG; nie Quellen mischen (AR-15).
        row.append(QUELLE if (xg_heim is not None or xg_auswaerts is not None) else None)
        row.append(QUELLE)
        rows.append(row)
    return rows


# Anzahl Spalten der Lang-Tabelle stats.match_stats_kategorie (siehe DDL in
# run_match_stats_step): eine Zeile je (game_id, periode, Kategorie).
KATEGORIE_SPALTEN = 12

# Zusaetzliche Wertebereichs-Grenzen der Lang-Tabelle je Sofascore-Key. Alle
# Prozent-Kategorien (einheit "%") werden generisch auf 0..100 begrenzt, xG auf
# 0..20; ausserhalb liegende Werte werden NULL (unbekannt), nie 0.
_KATEGORIE_XG_KEY = "expectedGoals"


def parse_statistik_kategorie_rows(
    payload: Any, game_id: int, katalog: list[dict[str, Any]]
) -> list[list[Any]]:
    """stats.match_stats_kategorie-Zeilen (Lang-Tabelle) aus einer statistics-Antwort.

    Der Katalog (validate_statistik_kategorien_config) legt Auswahl, Anzeige-
    Gruppe und Reihenfolge fest; die Payload-Struktur ist dieselbe wie bei
    parse_statistics_rows (statistics[] mit period und groups[].statisticsItems[]).
    Der erste Wert je Key ueber alle Gruppen gewinnt (Sofascore fuehrt manche
    Keys mehrfach). Fehlende Kategorien und Perioden bleiben weg, nie 0 (AR-17);
    Kategorien, die die Quelle nur als Gesamtwert fuehrt, tauchen nur unter der
    Periode gesamt auf (keine tote Halbzeit-Option). Zeilenlayout passend zur
    DDL: game_id, periode, gruppe, gruppe_reihenfolge, kategorie, label,
    einheit, ganzzahl, reihenfolge, heim, auswaerts, quelle.
    """
    if not katalog:
        return []
    keys = {eintrag["key"]: eintrag for eintrag in katalog}
    rows: list[list[Any]] = []
    gesehene_perioden: set[str] = set()
    for period_block in payload.get("statistics", []):
        if not isinstance(period_block, dict):
            continue
        periode = PERIODEN.get(period_block.get("period"))
        if periode is None or periode in gesehene_perioden:
            continue
        groups = period_block.get("groups")
        if not isinstance(groups, list):
            continue
        werte: dict[str, tuple[Any, Any]] = {}
        for group in groups:
            if not isinstance(group, dict):
                continue
            items = group.get("statisticsItems")
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                eintrag = keys.get(item.get("key"))
                if eintrag is None or eintrag["key"] in werte:
                    # Erster Treffer je Kategorie gewinnt (doppelte Keys ueber
                    # Gruppen hinweg ueberschreiben nichts).
                    continue
                caster = _as_count if eintrag["ganzzahl"] else _as_number
                heim = caster(item.get("homeValue"))
                auswaerts = caster(item.get("awayValue"))
                if eintrag.get("einheit") == "%":
                    heim = _begrenzt_bereich(heim, 0.0, 100.0)
                    auswaerts = _begrenzt_bereich(auswaerts, 0.0, 100.0)
                elif eintrag["key"] == _KATEGORIE_XG_KEY:
                    heim = _begrenzt_bereich(heim, 0.0, 20.0)
                    auswaerts = _begrenzt_bereich(auswaerts, 0.0, 20.0)
                if heim is not None or auswaerts is not None:
                    werte[eintrag["key"]] = (heim, auswaerts)
        if not werte:
            continue  # Periode ohne einen einzigen Katalog-Wert: keine Zeile
        gesehene_perioden.add(periode)
        for eintrag in katalog:
            paar = werte.get(eintrag["key"])
            if paar is None:
                continue  # Kategorie fehlt in dieser Periode: keine Zeile, nie 0
            heim, auswaerts = paar
            rows.append(
                [
                    game_id,
                    periode,
                    eintrag["gruppe"],
                    eintrag["gruppe_reihenfolge"],
                    eintrag["key"],
                    eintrag["name"],
                    eintrag["einheit"],
                    eintrag["ganzzahl"],
                    eintrag["reihenfolge"],
                    heim,
                    auswaerts,
                    QUELLE,
                ]
            )
    return rows


# Vertragliche Vorgaben, falls ein Aufrufer die sofascore-Sektion nicht
# durchreicht (direkte Step-Aufrufe in Tests). Der Build reicht immer die
# validierten Werte aus configs/domain.yaml durch (AR-13).
ABORT_STATUS_DEFAULT = (403, 429)
MAX_FEHLER_SERIE_DEFAULT = 10

# Zaehler der Request-Bilanz je Endpunkt (Story 10.1, AR-18).
BILANZ_KEYS = ("angefordert", "cache", "netz", "budget_abgeschnitten", "fehler", "leer")


class _SofascoreClient:
    """Cache-first-Zugriff mit Budget-, Bilanz- und Sperr-Buchhaltung.

    ``get`` liefert (payload, status): 'cache', 'netz', 'kein_budget',
    'kein_inhalt' oder 'fehler'. Nur echte Netz-Requests zaehlen gegen das
    Budget, Gecachtes ist gratis; jede Antwort wird vor dem Cache-Write gegen
    den dokumentierten Vertrag validiert (kein Garbage im Cache) und um die
    konfigurierten Strip-Felder erleichtert (Art. 9 DSGVO).

    Zweistufiger Fehlerpfad (Story 10.1): 404 bleibt der Einzelfall mit
    Negativ-Cache und Skip. Ein Statuscode aus ``abort_status`` (403, 429) und
    eine Serie von ``max_fehler_serie`` Fehlern ohne einen einzigen Erfolg
    sind Sperren und werfen ``QuellenSperre`` — die Phase stoppt sofort, ohne
    weiteren Request.
    """

    def __init__(
        self,
        data_dir: Path,
        budget: int,
        fetch_json: Callable[[str], Any],
        throttle: Throttle,
        summary: dict[str, Any],
        label: str = "Match-Stats",
        *,
        abort_status: Iterable[int] = ABORT_STATUS_DEFAULT,
        max_fehler_serie: int = MAX_FEHLER_SERIE_DEFAULT,
        strip_fields: dict[str, list[str]] | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.budget = budget
        self.fetch_json = fetch_json
        self.throttle = throttle
        self.summary = summary
        # Log-Prefix des nutzenden Build-Schritts (Story 2.4 teilt den
        # Client mit der Events-Phase): Meldungen bleiben zuordenbar.
        self.label = label
        self.netz_ok = 0
        self.netz_fehler = 0
        self.abort_status = frozenset(abort_status)
        self.max_fehler_serie = int(max_fehler_serie)
        self.fehler_serie = 0
        self.strip_fields = {
            str(endpunkt): frozenset(felder)
            for endpunkt, felder in (strip_fields or {}).items()
        }
        # Request-Bilanz je Endpunkt: angefordert, aus Cache bedient, real
        # uebers Netz, durch Budget abgeschnitten (AR-18).
        self.endpunkte: dict[str, dict[str, int]] = {}

    @property
    def budget_erschoepft(self) -> bool:
        return self.summary["requests"] >= self.budget

    def _bilanz(self, endpunkt: str) -> dict[str, int]:
        return self.endpunkte.setdefault(endpunkt, {key: 0 for key in BILANZ_KEYS})

    def _strip(self, endpunkt: str, payload: Any) -> tuple[Any, int]:
        felder = self.strip_fields.get(endpunkt)
        if not felder:
            return payload, 0
        return strip_felder(payload, felder)

    def _pruefe_fehler_serie(self, endpunkt: str) -> None:
        if self.fehler_serie < self.max_fehler_serie:
            return
        raise QuellenSperre(
            f"Sofascore blockt in Serie: {self.fehler_serie} Abruf(e) hintereinander "
            f"fehlgeschlagen, ohne einen einzigen Erfolg dazwischen (zuletzt "
            f"Endpunkt {endpunkt}). Die Phase stoppt, statt das Budget gegen eine "
            f"Wand zu fahren. Erfolgreiche Requests in diesem Lauf: {self.netz_ok}.",
            endpunkt=endpunkt,
        )

    def get(
        self,
        url: str,
        cache_name: str,
        validator: Callable[[Any], bool],
    ) -> tuple[Any | None, str]:
        endpunkt = endpunkt_name(cache_name)
        bilanz = self._bilanz(endpunkt)
        bilanz["angefordert"] += 1
        path = _cache_path(self.data_dir, cache_name)
        cached = _read_cache(path)
        if cached is not None:
            cached, entfernt = self._strip(endpunkt, cached)
            if entfernt:
                # Alt-Cache mit Gesundheitsdaten: beim Zugriff nachtraeglich
                # bereinigen. Den ganzen Bestand raeumt "cache-sweep" — auf
                # den Zufallszugriff allein darf man sich nicht verlassen.
                _write_cache(path, cached)
                log.info(
                    "%s: %d Feld(er) nachtraeglich aus der Cache-Datei %s "
                    "entfernt (cache.strip_fields, Art. 9 DSGVO).",
                    self.label,
                    entfernt,
                    path.name,
                )
            if validator(cached):
                self.summary["cache_treffer"] += 1
                bilanz["cache"] += 1
                # Ein Cache-Treffer ist ein Erfolg dazwischen: er bricht die
                # Fehler-Serie, sonst behauptet die Sperr-Meldung "ohne einen
                # einzigen Erfolg dazwischen", obwohl gerade einer war.
                self.fehler_serie = 0
                return cached, "cache"
        # Genereller 404-Negativ-Cache: jeder Endpoint mit .leer.json-Marker
        # ist ein bekannter Leer-Fall — kein Budget, kein erneuter Abruf.
        if self.known_empty(cache_name):
            self.summary["uebersprungen_404"] += 1
            bilanz["leer"] += 1
            log.info(
                "%s: %s ist als 404 (keine Daten) vorgemerkt — "
                "Abruf uebersprungen.",
                self.label,
                url,
            )
            return None, "kein_inhalt"
        if self.budget_erschoepft:
            bilanz["budget_abgeschnitten"] += 1
            return None, "kein_budget"
        self.throttle.wait()
        self.summary["requests"] += 1
        bilanz["netz"] += 1
        log.info(
            "%s: GET %s (Request %d von %d)",
            self.label,
            url,
            self.summary["requests"],
            self.budget,
        )
        try:
            payload = self.fetch_json(url)
        except FetchFehler as exc:
            self.netz_fehler += 1
            if exc.status == 404:
                # Definitives "keine Daten" (z. B. Event ohne Statistik-
                # Coverage): Marker-Datei, damit kein spaeterer Lauf das
                # Budget erneut dafuer ausgibt. Ein 404 ist ein definierter
                # Einzelfall und bricht die Fehler-Serie nicht.
                _write_cache(path.with_suffix(".leer.json"), {"http_status": 404})
                bilanz["leer"] += 1
                return None, "kein_inhalt"
            bilanz["fehler"] += 1
            if exc.status in self.abort_status:
                # Sperre: kein Retry, keine Drossel-Absenkung, kein weiterer
                # Request dieser Quelle in diesem Lauf.
                raise QuellenSperre(
                    f"Sofascore hat den Zugriff gesperrt (HTTP {exc.status} auf "
                    f"Endpunkt {endpunkt}): die Phase stoppt sofort, ohne weiteren "
                    f"Request. Erfolgreiche Requests in diesem Lauf: {self.netz_ok}.",
                    endpunkt=endpunkt,
                    status=exc.status,
                ) from exc
            self.fehler_serie += 1
            log.warning(
                "%s: Abruf fehlgeschlagen (%s) fuer %s — "
                "betroffenes Spiel wird uebersprungen.",
                self.label,
                exc,
                url,
            )
            self._pruefe_fehler_serie(endpunkt)
            return None, "fehler"
        if _ist_quell_leer(payload):
            # HTTP 200, aber die Quelle hat fuer dieses Event keinen Inhalt
            # (error-Envelope): wie ein 404 behandeln — Negativ-Marker, Skip,
            # KEIN Struktur-Fehler und deshalb kein fehler_serie-Hoch.
            _write_cache(path.with_suffix(".leer.json"), {"http_status": 200, "leer": True})
            bilanz["leer"] += 1
            return None, "kein_inhalt"
        if not validator(payload):
            self.netz_fehler += 1
            self.fehler_serie += 1
            bilanz["fehler"] += 1
            log.warning(
                "%s: Antwort von %s weicht strukturell vom "
                "Datenkatalog ab — betroffenes Spiel wird uebersprungen.",
                self.label,
                url,
            )
            self._pruefe_fehler_serie(endpunkt)
            return None, "fehler"
        self.netz_ok += 1
        self.fehler_serie = 0
        payload, _ = self._strip(endpunkt, payload)
        _write_cache(path, payload)
        return payload, "netz"

    def known_empty(self, cache_name: str) -> bool:
        """Traegt der Cache einen 404-Marker (Event ohne Statistik)?"""
        marker = _cache_path(self.data_dir, cache_name).with_suffix(".leer.json")
        return _read_cache(marker) is not None


def sperre_bilanz(
    exc: QuellenSperre, client: _SofascoreClient, letztes_spiel: int | None
) -> dict[str, Any]:
    """Phasen-Bilanz einer Sperre fuers Job-Log und fuers Manifest.

    Deutscher Klartext plus die Zahlen, die den Lauf nachvollziehbar machen:
    Quelle, Endpunkt, Statuscode, erfolgreiche Requests bis dahin und das
    letzte VOLLSTAENDIG geschriebene Spiel (nie ein halb geschriebenes).
    """
    return {
        "quelle": exc.quelle,
        "endpunkt": exc.endpunkt,
        "status": exc.status,
        "erfolgreiche_requests": client.netz_ok,
        "requests_gesamt": int(client.summary.get("requests", 0)),
        "letztes_spiel": letztes_spiel,
        "meldung": str(exc),
    }


def run_match_stats_step(
    db_path: Path,
    data_dir: Path,
    replacements: dict[str, str],
    *,
    config: dict[str, Any],
    statistik_kategorien: list[dict[str, Any]] | None = None,
    sofascore: dict[str, Any] | None = None,
    strip_fields: dict[str, list[str]] | None = None,
    resolver: EventResolver | None = None,
    fetch_json: Callable[[str], Any] = _fetch_json,
    throttle: Throttle | None = None,
) -> dict[str, Any]:
    """Schreibt stats.match_stats in die Staging-DB, degradierend.

    ``config`` ist die validierte match_stats-Sektion aus domain.yaml
    (inklusive ``tournaments``, dem kuratierten Turnier-Mapping);
    ``sofascore``/``strip_fields`` sind die validierten Quellen- und
    Cache-Sektionen (Sperr-Codes, Fehler-Serie, Art.-9-Strip); ``resolver``
    ist die geteilte, persistierte Zuordnung (Story 10.1) und wird mit der
    Events-Phase geteilt; ``fetch_json``/``throttle`` sind fuer Tests
    injizierbar (netzfrei mit JSON-Fixtures).

    Reihenfolge: juengste beendete Spiele zuerst (``ORDER BY date DESC``).
    Das bleibt bewusst so und wird NICHT auf die Round-Robin-Reihenfolge des
    Backfills umgestellt: die App zeigt Tagesspiele, ein gestern beendetes
    Spiel muss seine Statistik vor einem Spiel aus 2015 bekommen. Round-Robin
    loest ein Problem, das nur der Backfill hat (siehe snapshot/backfill.py).

    Gecachtes ist gratis, bei erschoepftem Budget bleiben die restlichen
    Spiele fuer den naechsten Lauf. Eine Quellen-Sperre (403/429, Fehler-
    Serie) stoppt die Phase sofort mit Bilanz; der Build laeuft weiter.
    Gematchte Spiele ohne kickoff_utc bekommen die Anstosszeit aus dem
    Sofascore-startTimestamp nachgetragen.
    """
    budget = int(config["request_budget"])
    threshold = float(config["fuzzy_threshold"])
    tournaments = {str(k): int(v) for k, v in config["tournaments"].items()}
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
            f"Match-Stats: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        con.execute(
            "CREATE TABLE stats.match_stats ("
            "game_id BIGINT, periode VARCHAR, "
            "ballbesitz_pct_heim DOUBLE, ballbesitz_pct_auswaerts DOUBLE, "
            "schuesse_heim BIGINT, schuesse_auswaerts BIGINT, "
            "schuesse_aufs_tor_heim BIGINT, schuesse_aufs_tor_auswaerts BIGINT, "
            "ecken_heim BIGINT, ecken_auswaerts BIGINT, "
            "fouls_heim BIGINT, fouls_auswaerts BIGINT, "
            "xg_heim DOUBLE, xg_auswaerts DOUBLE, "
            "xg_quelle VARCHAR, quelle VARCHAR)"
        )
        # Lang-Tabelle der vollen Team-Kategorien (Story 10.4): eine Zeile je
        # (game_id, periode, Kategorie), gruppiert und geordnet ueber die
        # Config (statistik_kategorien). Die schmale stats.match_stats bleibt
        # unveraendert (Kern-Kategorien, DQ, Backward-compat); diese Tabelle
        # traegt zusaetzlich alle geparsten Kategorien mit Anzeige-Gruppe.
        con.execute(
            "CREATE TABLE stats.match_stats_kategorie ("
            "game_id BIGINT, periode VARCHAR, "
            "gruppe VARCHAR, gruppe_reihenfolge INTEGER, "
            "kategorie VARCHAR, label VARCHAR, einheit VARCHAR, "
            "ganzzahl BOOLEAN, reihenfolge INTEGER, "
            "heim DOUBLE, auswaerts DOUBLE, quelle VARCHAR)"
        )
        # Zielmenge (Datenparitaet 2026-07-13): ALLE beendeten Spiele,
        # juengste zuerst — kickoff_utc ist kein Filter mehr, gematchte
        # Spiele ohne Anstosszeit bekommen sie per Backfill nachgetragen.
        raw_games = con.execute(
            "SELECT game_id, competition_id, season, round, date, "
            "home_club_name, away_club_name, kickoff_utc "
            "FROM core.game "
            "WHERE status = 'beendet' "
            "ORDER BY date DESC NULLS LAST, game_id"
        ).fetchall()

        summary: dict[str, Any] = {
            "spiele_kandidaten": len(raw_games),
            "spiele_mit_statistik": 0,
            "zeilen": 0,
            "kategorie_zeilen": 0,
            "requests": 0,
            "cache_treffer": 0,
            "unzuordenbar": 0,
            "budget_offen": 0,
            "ohne_statistik": 0,
            # Spiele, die an einem Quell-Fehler (Netz/Struktur) haengen
            # blieben, und Abrufe, die der 404-Marker eingespart hat.
            "quell_fehler": 0,
            "uebersprungen_404": 0,
            # Spiele ohne kickoff_utc, deren Anstosszeit aus dem
            # Sofascore-startTimestamp nachgetragen wurde.
            "kickoff_backfill": 0,
            # Zuordnungs-Kollisionen (zwei Spiele auf eine event-id): beide
            # Spiele verlieren ihre Statistik, nichts wird persistiert.
            "kollisionen": 0,
            # Request-Bilanz je Endpunkt und Sperr-Bilanz (Story 10.1, AR-18).
            "endpunkte": {},
            "sperre": None,
        }
        if not raw_games:
            log.info(
                "Match-Stats: 0 beendete Spiele im Bestand — nichts zu holen."
            )
            return summary

        # Zielspiele mit allem, was der Join braucht; Luecken (kein
        # Wettbewerbs-Mapping, keine Rundennummer) werden gesammelt geloggt.
        targets: list[_TargetGame] = []
        ohne_kickoff: set[int] = set()
        ohne_wettbewerb: dict[str, int] = {}
        ohne_runde = 0
        for game_id, comp, season, round_label, game_date, home, away, kickoff in (
            raw_games
        ):
            comp = None if comp is None else str(comp)
            if comp not in tournaments:
                ohne_wettbewerb[comp or "unbekannt"] = (
                    ohne_wettbewerb.get(comp or "unbekannt", 0) + 1
                )
                continue
            round_number = _round_number(round_label)
            if round_number is None and round_label is not None:
                # Benannte Sonderrunde (z. B. "Relegation 1st leg"): kein
                # Spieltags-Label, keine Discovery ueber events/round.
                log.debug(
                    "Match-Stats: Runde %r von Spiel %s ist kein "
                    "Spieltags-Label — keine Sofascore-Discovery.",
                    round_label,
                    game_id,
                )
            if (
                round_number is None
                or season is None
                or game_date is None
                or not home
                or not away
            ):
                ohne_runde += 1
                continue
            if kickoff is None:
                ohne_kickoff.add(int(game_id))
            targets.append(
                _TargetGame(
                    game_id=int(game_id),
                    competition_id=comp,
                    season=int(season),
                    round_number=round_number,
                    date=game_date,
                    home_name=str(home),
                    away_name=str(away),
                )
            )
        if ohne_wettbewerb:
            log.info(
                "Match-Stats: %d Spiel(e) in Wettbewerben ohne Sofascore-"
                "Turnier-ID — bleiben ohne Statistik: %s",
                sum(ohne_wettbewerb.values()),
                ", ".join(f"{c} ({n})" for c, n in sorted(ohne_wettbewerb.items())),
            )
        if ohne_runde:
            log.info(
                "Match-Stats: %d Spiel(e) ohne auswertbare Runde/Saison/"
                "Datum/Teams — bleiben ohne Statistik.",
                ohne_runde,
            )
        if not targets:
            log.info("Match-Stats: kein Spiel mit Sofascore-Discovery-Pfad im Bestand.")
            return summary

        client = _SofascoreClient(
            data_dir,
            budget,
            fetch_json,
            throttle or Throttle(MIN_INTERVAL_S),
            summary,
            abort_status=abort_status,
            max_fehler_serie=max_fehler_serie,
            strip_fields=strip_fields,
        )
        season_payloads: dict[int, Any] = {}
        events_payloads: dict[tuple[int, int, int], Any] = {}
        kickoff_backfills: dict[int, tuple[str, int]] = {}
        rows: list[list[Any]] = []
        kategorie_rows: list[list[Any]] = []
        geschriebene_spiele: set[int] = set()
        letztes_spiel: int | None = None

        try:
            for game in targets:
                tournament_id = tournaments[game.competition_id]
                # 1) Saison-ID (eine seasons-Antwort je Turnier, memoisiert).
                if tournament_id not in season_payloads:
                    payload, status = client.get(
                        f"{SOFASCORE_API}/unique-tournament/{tournament_id}/seasons",
                        f"seasons_{tournament_id}.json",
                        _valid_seasons,
                    )
                    if status == "kein_budget":
                        summary["budget_offen"] += 1
                        continue
                    season_payloads[tournament_id] = payload  # auch None (Fehler)
                seasons = season_payloads[tournament_id]
                if seasons is None:
                    # Quell-Ausfall: Spiel uebersprungen; die Logzeile stand beim
                    # ersten fehlgeschlagenen Abruf dieses Turniers.
                    summary["quell_fehler"] += 1
                    continue
                season_id = _resolve_season_id(seasons, game.season)
                if season_id is None:
                    summary["unzuordenbar"] += 1
                    log.info(
                        "Match-Stats: Saison %s (%s) nicht in der Sofascore-"
                        "seasons-Liste von Turnier %d — Spiel %d bleibt ohne "
                        "Statistik.",
                        game.season,
                        _season_year_code(game.season),
                        tournament_id,
                        game.game_id,
                    )
                    continue

                # 2) Events der Runde (dokumentierter Discovery-Endpoint).
                events_key = (tournament_id, season_id, game.round_number)
                if events_key not in events_payloads:
                    payload, status = client.get(
                        f"{SOFASCORE_API}/unique-tournament/{tournament_id}"
                        f"/season/{season_id}/events/round/{game.round_number}",
                        f"events_{tournament_id}_{season_id}_r{game.round_number}.json",
                        _valid_events,
                    )
                    if status == "kein_budget":
                        summary["budget_offen"] += 1
                        continue
                    events_payloads[events_key] = payload
                    if payload is not None:
                        if payload.get("hasNextPage"):
                            # Der Datenkatalog dokumentiert fuer events/round/{r}
                            # keinen Seiten-Parameter: weitere Seiten sind nicht
                            # abrufbar — sichtbar machen statt still verlieren.
                            log.warning(
                                "Match-Stats: Runden-Events von Turnier %d, "
                                "Saison %d, Runde %d melden hasNextPage — der "
                                "Katalog dokumentiert keinen Seiten-Parameter, "
                                "weitere Seiten bleiben ungeholt (Events dieser "
                                "Runde koennten fehlen).",
                                tournament_id,
                                season_id,
                                game.round_number,
                            )
                        resolver.merke_events(payload["events"])
                events = events_payloads[events_key]
                if events is None:
                    summary["quell_fehler"] += 1
                    continue

                # 3) Zuordnung: persistierte Zuordnung zuerst, sonst Fuzzy
                # (Datum plus beidseitiger Namens-Match, nie falsch zuordnen).
                event_id, event = resolve_event(
                    resolver, game, events["events"], threshold, replacements
                )
                if event_id is None:
                    summary["unzuordenbar"] += 1
                    log.info(
                        "Match-Stats: kein Sofascore-Event fuer Spiel %d "
                        "(%s — %s, %s) unter Schwelle %.2f — bleibt ohne Statistik.",
                        game.game_id,
                        game.home_name,
                        game.away_name,
                        game.date.isoformat(),
                        threshold,
                    )
                    continue

                # 3b) kickoff_utc-Backfill (Datenparitaet 2026-07-13): nur fuer
                # Spiele OHNE Anstosszeit — ESPN bleibt Primaerquelle, vorhandene
                # Werte werden nie ueberschrieben (apply_kickoff_backfill).
                if event is not None and game.game_id in ohne_kickoff:
                    start = event_start_timestamp(event)
                    if start is not None:
                        kickoff_backfills[game.game_id] = (game.competition_id, start)

                # 4) Statistiken (immutabel fuer beendete Spiele: Cache gilt
                # immer); den 404-Marker prueft client.get generisch.
                payload, status = client.get(
                    f"{SOFASCORE_API}/event/{event_id}/statistics",
                    f"statistics_{event_id}.json",
                    _valid_statistics,
                )
                if status == "kein_budget":
                    summary["budget_offen"] += 1
                    continue
                if status == "kein_inhalt":
                    summary["ohne_statistik"] += 1
                    log.info(
                        "Match-Stats: Sofascore hat keine Statistik fuer Event %d "
                        "(Spiel %d) — bleibt ohne Zeile.",
                        event_id,
                        game.game_id,
                    )
                    continue
                if payload is None:
                    summary["quell_fehler"] += 1
                    continue
                game_rows = parse_statistics_rows(payload, game.game_id)
                # Volle Kategorien in die Lang-Tabelle (Story 10.4), aus
                # demselben Cache-Payload, ohne zusaetzlichen Request.
                if statistik_kategorien:
                    kategorie_rows.extend(
                        parse_statistik_kategorie_rows(
                            payload, game.game_id, statistik_kategorien
                        )
                    )
                if game_rows:
                    rows.extend(game_rows)
                    geschriebene_spiele.add(game.game_id)
                    summary["spiele_mit_statistik"] += 1
                    letztes_spiel = game.game_id
                else:
                    summary["ohne_statistik"] += 1
        except QuellenSperre as exc:
            # Phasengrenze: die Sperre endet NUR diese Phase. Die bis hierhin
            # geholten Zeilen bleiben gueltig und werden geschrieben, der Build
            # laeuft mit den uebrigen Phasen weiter (NFR-3).
            summary["sperre"] = sperre_bilanz(exc, client, letztes_spiel)
            log.warning("Match-Stats: %s", exc)

        # Zuordnungs-Kollisionen (Story 10.1): zwei Spiele auf einer event-id.
        # Keine der beiden Zuordnungen wird persistiert UND keines der beiden
        # Spiele behaelt eine Statistik, die aus dem Event des anderen stammen
        # koennte — lieber keine Zeile als die eines fremden Spiels (AR-5).
        if resolver.kollidierte_spiele:
            summary["kollisionen"] = len(resolver.kollidierte_spiele)
            entwertet = geschriebene_spiele & resolver.kollidierte_spiele
            if entwertet:
                rows = [row for row in rows if row[0] not in entwertet]
                kategorie_rows = [
                    row for row in kategorie_rows if row[0] not in entwertet
                ]
                summary["spiele_mit_statistik"] -= len(entwertet)
                log.warning(
                    "Match-Stats: %d Spiel(e) verlieren ihre Statistik wieder, "
                    "weil ihre Sofascore-Zuordnung mit einem anderen Spiel "
                    "kollidiert: %s.",
                    len(entwertet),
                    ", ".join(str(gid) for gid in sorted(entwertet)),
                )
            for game_id in resolver.kollidierte_spiele:
                kickoff_backfills.pop(game_id, None)

        summary["endpunkte"] = client.endpunkte
        if rows:
            placeholders = ", ".join("?" for _ in range(16))
            con.executemany(
                f"INSERT INTO stats.match_stats VALUES ({placeholders})", rows
            )
        if kategorie_rows:
            kat_placeholders = ", ".join("?" for _ in range(KATEGORIE_SPALTEN))
            con.executemany(
                f"INSERT INTO stats.match_stats_kategorie VALUES ({kat_placeholders})",
                kategorie_rows,
            )
        summary["zeilen"] = len(rows)
        summary["kategorie_zeilen"] = len(kategorie_rows)
        summary["kickoff_backfill"] = apply_kickoff_backfill(
            con, kickoff_backfills, "Match-Stats"
        )

        if summary["budget_offen"]:
            log.info(
                "Match-Stats: Request-Budget (%d) erschoepft — %d Spiel(e) "
                "bleiben fuer den naechsten Lauf.",
                budget,
                summary["budget_offen"],
            )
        if summary["requests"] and client.netz_ok == 0:
            log.warning(
                "Match-Stats: Sofascore war in diesem Lauf nicht nutzbar "
                "(alle %d Netz-Request(s) fehlgeschlagen, z. B. Blockade) — "
                "es zaehlt nur Gecachtes, der naechste Lauf versucht es erneut.",
                summary["requests"],
            )
        log.info(
            "Match-Stats: %d von %d beendeten Spielen mit Statistik "
            "(%d Zeile(n); %d Request(s), %d Cache-Treffer, %d unzuordenbar, "
            "%d ohne Quell-Statistik, %d wegen Budget offen, %d an "
            "Quell-Fehlern haengen geblieben).",
            summary["spiele_mit_statistik"],
            summary["spiele_kandidaten"],
            summary["zeilen"],
            summary["requests"],
            summary["cache_treffer"],
            summary["unzuordenbar"],
            summary["ohne_statistik"],
            summary["budget_offen"],
            summary["quell_fehler"],
        )
        # Zuordnung persistieren: der naechste Lauf liest sie und fuzzt nur
        # noch, was fehlt. Der Build teilt den Resolver mit der Events-Phase
        # und speichert danach erneut (idempotent ueber die dirty-Marke).
        resolver.save()
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Match-Stats: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()


# Oeffentliche Namen fuer den Events-Schritt (Story 2.4, game_events.py) und
# den Backfill (Story 10.1, backfill.py): dieselbe Discovery (seasons/events/
# resolve_event), derselbe cache-first-Client, derselbe kickoff-Backfill
# (event_start_timestamp, apply_kickoff_backfill) und derselbe Sperr-Vertrag
# (QuellenSperre) — keine _privaten Importe ueber Modulgrenzen (Muster aus
# mapping/ingest.py).
SofascoreClient = _SofascoreClient
TargetGame = _TargetGame
default_fetch_json = _fetch_json
resolve_season_id = _resolve_season_id
parse_round_number = _round_number
season_year_code = _season_year_code
is_valid_seasons = _valid_seasons
is_valid_events = _valid_events
is_valid_statistics = _valid_statistics
is_valid_shotmap = _valid_shotmap
cache_path = _cache_path
read_cache = _read_cache
write_cache = _write_cache
