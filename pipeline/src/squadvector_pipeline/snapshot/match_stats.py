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
from typing import Any, Callable
from zoneinfo import ZoneInfo

import duckdb
from rapidfuzz import fuzz

from squadvector_core.text import normalize_name

from ..inventory.throttle import Throttle
from . import SnapshotError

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
    return candidates[0][2]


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


class _SofascoreClient:
    """Cache-first-Zugriff mit Budget- und Ausfall-Buchhaltung.

    ``get`` liefert (payload, status): 'cache', 'netz', 'kein_budget'
    oder 'fehler'. Nur echte Netz-Requests zaehlen gegen das Budget,
    Gecachtes ist gratis; jede Antwort wird vor dem Cache-Write gegen den
    dokumentierten Vertrag validiert (kein Garbage im Cache).
    """

    def __init__(
        self,
        data_dir: Path,
        budget: int,
        fetch_json: Callable[[str], Any],
        throttle: Throttle,
        summary: dict[str, int],
        label: str = "Match-Stats",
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

    @property
    def budget_erschoepft(self) -> bool:
        return self.summary["requests"] >= self.budget

    def get(
        self,
        url: str,
        cache_name: str,
        validator: Callable[[Any], bool],
    ) -> tuple[Any | None, str]:
        path = _cache_path(self.data_dir, cache_name)
        cached = _read_cache(path)
        if cached is not None and validator(cached):
            self.summary["cache_treffer"] += 1
            return cached, "cache"
        # Genereller 404-Negativ-Cache: jeder Endpoint mit .leer.json-Marker
        # ist ein bekannter Leer-Fall — kein Budget, kein erneuter Abruf.
        if self.known_empty(cache_name):
            self.summary["uebersprungen_404"] += 1
            log.info(
                "%s: %s ist als 404 (keine Daten) vorgemerkt — "
                "Abruf uebersprungen.",
                self.label,
                url,
            )
            return None, "kein_inhalt"
        if self.budget_erschoepft:
            return None, "kein_budget"
        self.throttle.wait()
        self.summary["requests"] += 1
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
                # Budget erneut dafuer ausgibt.
                _write_cache(path.with_suffix(".leer.json"), {"http_status": 404})
                return None, "kein_inhalt"
            log.warning(
                "%s: Abruf fehlgeschlagen (%s) fuer %s — "
                "betroffenes Spiel wird uebersprungen.",
                self.label,
                exc,
                url,
            )
            return None, "fehler"
        if not validator(payload):
            self.netz_fehler += 1
            log.warning(
                "%s: Antwort von %s weicht strukturell vom "
                "Datenkatalog ab — betroffenes Spiel wird uebersprungen.",
                self.label,
                url,
            )
            return None, "fehler"
        self.netz_ok += 1
        _write_cache(path, payload)
        return payload, "netz"

    def known_empty(self, cache_name: str) -> bool:
        """Traegt der Cache einen 404-Marker (Event ohne Statistik)?"""
        marker = _cache_path(self.data_dir, cache_name).with_suffix(".leer.json")
        return _read_cache(marker) is not None


def run_match_stats_step(
    db_path: Path,
    data_dir: Path,
    replacements: dict[str, str],
    *,
    config: dict[str, Any],
    fetch_json: Callable[[str], Any] = _fetch_json,
    throttle: Throttle | None = None,
) -> dict[str, int]:
    """Schreibt stats.match_stats in die Staging-DB, degradierend.

    ``config`` ist die validierte match_stats-Sektion aus domain.yaml
    (inklusive ``tournaments``, dem kuratierten Turnier-Mapping);
    ``fetch_json``/``throttle`` sind fuer Tests injizierbar (netzfrei mit
    JSON-Fixtures). Reihenfolge: juengste beendete Spiele zuerst (Datum,
    kickoff_utc ist kein Filter mehr — Datenparitaet 2026-07-13),
    Gecachtes ist gratis, bei erschoepftem Budget bleiben die restlichen
    Spiele fuer den naechsten Lauf. Gematchte Spiele ohne kickoff_utc
    bekommen die Anstosszeit aus dem Sofascore-startTimestamp nachgetragen.
    """
    budget = int(config["request_budget"])
    threshold = float(config["fuzzy_threshold"])
    tournaments = {str(k): int(v) for k, v in config["tournaments"].items()}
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

        summary = {
            "spiele_kandidaten": len(raw_games),
            "spiele_mit_statistik": 0,
            "zeilen": 0,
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
            data_dir, budget, fetch_json, throttle or Throttle(MIN_INTERVAL_S), summary
        )
        season_payloads: dict[int, Any] = {}
        events_payloads: dict[tuple[int, int, int], Any] = {}
        gesehene_events: set[int] = set()
        gematchte_events: set[int] = set()
        kickoff_backfills: dict[int, tuple[str, int]] = {}
        rows: list[list[Any]] = []

        for game in targets:
            tournament_id = tournaments[game.competition_id]
            # 1) Saison-ID (eine seasons-Antwort je Turnier, im Lauf memoisiert).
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
                    for event in payload["events"]:
                        if isinstance(event, dict) and isinstance(
                            event.get("id"), int
                        ):
                            gesehene_events.add(event["id"])
            events = events_payloads[events_key]
            if events is None:
                summary["quell_fehler"] += 1
                continue

            # 3) Join Datum + Team-Namens-Match (nie falsch zuordnen).
            event = match_event(game, events["events"], threshold, replacements)
            if event is None:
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
            try:
                event_id = int(event["id"])
            except (KeyError, TypeError, ValueError):
                # Gematchtes Event ohne numerische id: Spiel ueberspringen,
                # nie den Build abbrechen.
                summary["unzuordenbar"] += 1
                log.info(
                    "Match-Stats: Sofascore-Event ohne numerische id fuer "
                    "Spiel %d — bleibt ohne Statistik.",
                    game.game_id,
                )
                continue
            gematchte_events.add(event_id)

            # 3b) kickoff_utc-Backfill (Datenparitaet 2026-07-13): nur fuer
            # Spiele OHNE Anstosszeit — ESPN bleibt Primaerquelle, vorhandene
            # Werte werden nie ueberschrieben (apply_kickoff_backfill).
            if game.game_id in ohne_kickoff:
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
            if game_rows:
                rows.extend(game_rows)
                summary["spiele_mit_statistik"] += 1
            else:
                summary["ohne_statistik"] += 1

        if rows:
            placeholders = ", ".join("?" for _ in range(16))
            con.executemany(
                f"INSERT INTO stats.match_stats VALUES ({placeholders})", rows
            )
        summary["zeilen"] = len(rows)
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
        nicht_gematcht = len(gesehene_events - gematchte_events)
        if nicht_gematcht:
            log.info(
                "Match-Stats: %d Sofascore-Event(s) der geladenen Runden ohne "
                "Zuordnung zu einem kanonischen Spiel (z. B. Spiele "
                "ausserhalb des kanonischen Bestands).",
                nicht_gematcht,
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
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Match-Stats: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()


# Oeffentliche Namen fuer den Events-Schritt (Story 2.4, game_events.py):
# dieselbe Discovery (seasons/events/match_event), derselbe cache-first-
# Client und derselbe kickoff-Backfill (event_start_timestamp,
# apply_kickoff_backfill) — keine _privaten Importe ueber Modulgrenzen
# (Muster aus mapping/ingest.py).
SofascoreClient = _SofascoreClient
TargetGame = _TargetGame
default_fetch_json = _fetch_json
resolve_season_id = _resolve_season_id
parse_round_number = _round_number
season_year_code = _season_year_code
is_valid_seasons = _valid_seasons
is_valid_events = _valid_events
