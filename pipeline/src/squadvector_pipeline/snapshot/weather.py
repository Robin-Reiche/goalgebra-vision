"""Wetter-Build-Schritt (Story 2.2): Open-Meteo je Spiel mit Anstosszeit.

Laeuft nach den Sofascore-Phasen (Match-Stats/Events) und vor dem DQ-Gate —
seit der Datenparitaet 2026-07-13 bewusst HINTER den Sofascore-Phasen, weil
die kickoff_utc aus dem Sofascore-startTimestamp nachtragen und das
Wetter-Targeting die Anstosszeit braucht: joint die kuratierten
Stadion-Geocodes (``configs/stadion_geocodes.yaml``) auf die Heimvereine
aller Spiele mit ``kickoff_utc`` und schreibt ``stats.game_weather``
(game_id, temperatur_c, niederschlag_mm, wind_kmh, quelle) in die
Staging-DB. Nur die drei AC-Felder zur Kickoff-Stunde; NULL heisst
unbekannt, nie 0. Spiele ohne Anstosszeit oder ohne Geocode bekommen nie
eine Zeile.

Quellen-Split laut Datenkatalog (Abschnitt 12): die Archive-API (ERA5)
laeuft der Gegenwart ~5 Tage hinterher, juengere und kommende Spiele holt
die Forecast-API mit ``past_days`` (gleiche Variablennamen). Abrufe sind
cache-first unter ``DATA_DIR/raw/wetter/`` (atomares .part->rename-Muster
wie der Mapping-Ingest), sequenziell mit ``Throttle``, mehrere Stadien je
Request (Komma-Listen, Katalog-Batch). Nichterreichbarkeit von Open-Meteo
degradiert nur das Wetter (Zeilen fehlen, Logzeile), bricht nie den Build.
"""

from __future__ import annotations

import http.client
import json
import logging
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable
from zoneinfo import ZoneInfo

import duckdb
import yaml

from ..brand import PIPELINE_USER_AGENT
from ..inventory.throttle import Throttle
from . import SnapshotError

log = logging.getLogger("squadvector.snapshot")

GEOCODES_FILENAME = "stadion_geocodes.yaml"

# Endpunkte und Kern-Variablen laut Datenkatalog (live verifiziert):
# temperature_2m (Grad C), precipitation (mm), wind_speed_10m (km/h).
ARCHIVE_BASE = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_BASE = "https://api.open-meteo.com/v1/forecast"
HOURLY_VARS = "temperature_2m,precipitation,wind_speed_10m"

# Archive hat ~5 Tage Verzoegerung (Katalog-Fallstrick): Spiele juenger als
# diese Schwelle (relativ zum Build-Stichtag) laufen ueber die Forecast-API.
ARCHIVE_DELAY_DAYS = 6
# Forecast-API-Grenzen: past_days 0..92, forecast_days 1..16.
FORECAST_MAX_PAST_DAYS = 92
FORECAST_MAX_DAYS = 16

# Fair-Use-Drossel: sequenziell, mindestens 1 s Abstand (NFR-2-Untergrenze).
MIN_INTERVAL_S = 1.0
# Stadien je Request (Komma-Listen laut Katalog); klein gehalten, damit
# einzelne Antworten handlich bleiben.
BATCH_SIZE = 10

QUELLE_ARCHIVE = "open-meteo-archive"
QUELLE_FORECAST = "open-meteo-forecast"

# Tages-TTL des Forecast-Caches: Prognosen aendern sich, ein Eintrag zaehlt
# nur am Berlin-Tag seines Abrufs als Treffer (gleiche Tageslogik wie die
# API, AD-7). Der Archive-Cache bleibt unveraenderlich.
BERLIN_TZ = ZoneInfo("Europe/Berlin")


@dataclass(frozen=True)
class StadiumGeocode:
    """Kuratierter Stadionstandort eines Heimvereins (WGS84)."""

    club_id: int
    stadion: str
    lat: float
    lon: float


def load_stadion_geocodes(path: Path) -> dict[int, StadiumGeocode] | None:
    """Laedt und validiert configs/stadion_geocodes.yaml.

    Eine fehlende Datei ist Degradation, kein Abbruch (None: die
    Wetter-Phase laeuft dann ohne Geocodes und schreibt keine Zeilen).
    Eine vorhandene, aber kaputte Datei ist ein Config-Fehler und bricht
    den Build mit deutscher Meldung ab — analog zur competitions-Validierung.
    """
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as exc:
        raise SnapshotError(
            f"configs/{GEOCODES_FILENAME} ist nicht lesbar ({path}): {exc}"
        ) from exc
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise SnapshotError(
            f"configs/{GEOCODES_FILENAME} ist kein gueltiges YAML: {exc}"
        ) from exc
    if not isinstance(data, dict) or not isinstance(data.get("stadien"), dict):
        raise SnapshotError(
            f"configs/{GEOCODES_FILENAME}: Abschnitt 'stadien' fehlt oder ist "
            "kein Mapping club_id -> Eintrag."
        )
    geocodes: dict[int, StadiumGeocode] = {}
    for raw_club_id, entry in data["stadien"].items():
        if not isinstance(raw_club_id, int) or isinstance(raw_club_id, bool):
            raise SnapshotError(
                f"configs/{GEOCODES_FILENAME}: Schluessel '{raw_club_id}' ist "
                "keine ganzzahlige club_id."
            )
        if not isinstance(entry, dict):
            raise SnapshotError(
                f"configs/{GEOCODES_FILENAME}: Eintrag fuer club_id "
                f"{raw_club_id} ist kein Mapping (stadion, lat, lon)."
            )
        unknown = sorted(str(k) for k in entry if k not in {"stadion", "lat", "lon"})
        if unknown:
            raise SnapshotError(
                f"configs/{GEOCODES_FILENAME}: club_id {raw_club_id} traegt "
                f"unbekannte(s) Feld(er) {', '.join(unknown)}. "
                "Erlaubt: stadion, lat, lon."
            )
        stadion = entry.get("stadion")
        if not isinstance(stadion, str) or not stadion.strip():
            raise SnapshotError(
                f"configs/{GEOCODES_FILENAME}: club_id {raw_club_id} braucht "
                "ein nicht-leeres Feld 'stadion'."
            )
        lat = entry.get("lat")
        lon = entry.get("lon")
        for name, value, low, high in (("lat", lat, -90, 90), ("lon", lon, -180, 180)):
            if (
                not isinstance(value, (int, float))
                or isinstance(value, bool)
                or not low <= value <= high
            ):
                raise SnapshotError(
                    f"configs/{GEOCODES_FILENAME}: club_id {raw_club_id} hat "
                    f"ein ungueltiges Feld '{name}' ({value!r}); erwartet wird "
                    f"eine Zahl zwischen {low} und {high}."
                )
        geocodes[raw_club_id] = StadiumGeocode(
            club_id=raw_club_id,
            stadion=stadion.strip(),
            lat=float(lat),
            lon=float(lon),
        )
    return geocodes


def _fetch_json(url: str) -> Any:
    """Ein GET, JSON-Antwort; Netz-/Formatfehler behandelt der Aufrufer."""
    request = urllib.request.Request(
        url, headers={"User-Agent": PIPELINE_USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _cache_path(data_dir: Path, kind: str, club_id: int) -> Path:
    return data_dir / "raw" / "wetter" / f"{kind}_{club_id}.json"


def _write_cache(path: Path, payload: dict[str, Any]) -> None:
    """Atomares Schreiben (.part -> rename), Muster aus mapping/ingest.py.

    Schreibfehler (z. B. volle Platte) degradieren nur den Cache: der Build
    laeuft mit der frischen Antwort weiter, der naechste Lauf holt neu.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(path.suffix + ".part")
        part.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        part.rename(path)
    except OSError as exc:
        log.warning(
            "Wetter: Cache-Datei %s liess sich nicht schreiben (%s) — "
            "Build laeuft ohne Cache-Eintrag weiter.",
            path,
            exc,
        )


def _read_cache(path: Path) -> dict[str, Any] | None:
    """Cache-Datei lesen; kaputte Dateien zaehlen als Miss (Neuabruf)."""
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        log.warning("Wetter: Cache-Datei %s ist nicht lesbar — wird neu geholt.", path)
        return None
    return data if isinstance(data, dict) else None


def _hourly_lookup(response: Any) -> dict[str, dict[str, Any]] | None:
    """Stundenwerte einer Open-Meteo-Antwort als time -> {var: wert}.

    None bei struktureller Abweichung vom dokumentierten Vertrag
    (hourly.time plus Variablen-Listen, Katalog Abschnitt 12).
    """
    if not isinstance(response, dict):
        return None
    hourly = response.get("hourly")
    if not isinstance(hourly, dict) or not isinstance(hourly.get("time"), list):
        return None
    times = hourly["time"]
    lookup: dict[str, dict[str, Any]] = {}
    for index, stamp in enumerate(times):
        values: dict[str, Any] = {}
        for var in ("temperature_2m", "precipitation", "wind_speed_10m"):
            series = hourly.get(var)
            values[var] = (
                series[index]
                if isinstance(series, list) and index < len(series)
                else None
            )
        lookup[str(stamp)] = values
    return lookup


def _as_number(value: Any) -> float | None:
    """Werte tolerant nach float; alles Unplausible bleibt NULL (unbekannt)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


@dataclass
class _ClubPlan:
    """Abruf-Plan je (Verein, Quelle): Spiele plus benoetigter Datumsbereich."""

    geocode: StadiumGeocode
    kind: str  # "archive" | "forecast"
    games: list[tuple[int, datetime]]

    @property
    def start(self) -> date:
        return min(kickoff.date() for _, kickoff in self.games)

    @property
    def end(self) -> date:
        return max(kickoff.date() for _, kickoff in self.games)


def _archive_url(plans: list[_ClubPlan]) -> str:
    """Batch-Request (Komma-Listen) ueber den gemeinsamen Datumsbereich.

    timezone=UTC, damit hourly.time direkt gegen kickoff_utc joint —
    keine Offset-Rechnung, keine Lokalzeit.
    """
    params = {
        "latitude": ",".join(str(p.geocode.lat) for p in plans),
        "longitude": ",".join(str(p.geocode.lon) for p in plans),
        "start_date": min(p.start for p in plans).isoformat(),
        "end_date": max(p.end for p in plans).isoformat(),
        "hourly": HOURLY_VARS,
        "timezone": "UTC",
    }
    return f"{ARCHIVE_BASE}?{urllib.parse.urlencode(params)}"


def _forecast_url(plans: list[_ClubPlan], today: date) -> str:
    """Forecast mit past_days fuer die juengsten Tage (Katalog-Fallstrick)."""
    past_days = max(
        0, min(FORECAST_MAX_PAST_DAYS, (today - min(p.start for p in plans)).days)
    )
    forecast_days = max(
        1, min(FORECAST_MAX_DAYS, (max(p.end for p in plans) - today).days + 1)
    )
    params = {
        "latitude": ",".join(str(p.geocode.lat) for p in plans),
        "longitude": ",".join(str(p.geocode.lon) for p in plans),
        "hourly": HOURLY_VARS,
        "past_days": str(past_days),
        "forecast_days": str(forecast_days),
        "timezone": "UTC",
    }
    return f"{FORECAST_BASE}?{urllib.parse.urlencode(params)}"


def _split_batch_response(response: Any, size: int) -> list[Any] | None:
    """Batch-Antworten sind ein JSON-Array in Request-Reihenfolge, einzelne
    Orte ein Objekt (Katalog). Alles andere ist strukturelle Abweichung."""
    if isinstance(response, list):
        return response if len(response) == size else None
    if isinstance(response, dict) and size == 1:
        return [response]
    return None


def _covers(cached: dict[str, Any], plan: _ClubPlan) -> bool:
    """Deckt der Archive-Cache Standort und Datumsbereich des Plans ab?"""
    try:
        return (
            float(cached.get("lat")) == plan.geocode.lat
            and float(cached.get("lon")) == plan.geocode.lon
            and str(cached.get("start_date")) <= plan.start.isoformat()
            and str(cached.get("end_date")) >= plan.end.isoformat()
        )
    except (TypeError, ValueError):
        return False


def _same_berlin_day(geladen: Any, cutoff: datetime) -> bool:
    """Stammt der Forecast-Cache vom selben Berlin-Tag wie der Stichtag?

    Prognosen aendern sich: ein Eintrag von einem frueheren Tag zaehlt als
    Miss (Neuabruf), ein fehlender oder unlesbarer geladen-Wert ebenfalls.
    """
    if not isinstance(geladen, str):
        return False
    try:
        loaded = datetime.fromisoformat(geladen)
    except ValueError:
        return False
    if loaded.tzinfo is None:
        loaded = loaded.replace(tzinfo=timezone.utc)
    reference = cutoff if cutoff.tzinfo else cutoff.replace(tzinfo=timezone.utc)
    return loaded.astimezone(BERLIN_TZ).date() == reference.astimezone(BERLIN_TZ).date()


def _archive_cacheable(response: Any, plan: _ClubPlan) -> bool:
    """Traegt die Archive-Antwort mindestens einen Wert fuer eine der
    angefragten Kickoff-Stunden?

    An der ERA5-Verzoegerungsgrenze liefert die Archive-API komplett leere
    Stunden; die duerfen nicht in den unveraenderlichen Archive-Cache, sonst
    holt kein spaeterer Build die inzwischen vorhandenen Werte nach. Die
    Antwort dieses Laufs wird trotzdem verwendet.
    """
    lookup = _hourly_lookup(response)
    if lookup is None:
        return False
    for _, kickoff in plan.games:
        values = lookup.get(kickoff.strftime("%Y-%m-%dT%H:00"))
        if values is not None and any(
            _as_number(values.get(var)) is not None
            for var in ("temperature_2m", "precipitation", "wind_speed_10m")
        ):
            return True
    return False


def run_weather_step(
    db_path: Path,
    data_dir: Path,
    geocodes: dict[int, StadiumGeocode] | None,
    *,
    cutoff: datetime,
    fetch_json: Callable[[str], Any] = _fetch_json,
    throttle: Throttle | None = None,
) -> dict[str, int]:
    """Schreibt stats.game_weather in die Staging-DB, degradierend.

    ``cutoff`` (Build-Stichtag, die einzige Uhr) entscheidet den
    Archive/Forecast-Split. ``fetch_json``/``throttle`` sind fuer Tests
    injizierbar (netzfrei mit JSON-Fixtures).
    """
    try:
        con = duckdb.connect(str(db_path))
    except duckdb.Error as exc:
        raise SnapshotError(
            f"Wetter: Staging-DB {db_path} laesst sich nicht oeffnen: {exc}"
        ) from exc
    try:
        con.execute(
            "CREATE TABLE stats.game_weather ("
            "game_id BIGINT, temperatur_c DOUBLE, niederschlag_mm DOUBLE, "
            "wind_kmh DOUBLE, quelle VARCHAR)"
        )
        games = con.execute(
            "SELECT game_id, home_club_id, home_club_name, kickoff_utc "
            "FROM core.game "
            "WHERE kickoff_utc IS NOT NULL ORDER BY game_id"
        ).fetchall()

        summary = {
            "spiele_mit_kickoff": len(games),
            "spiele_mit_wetter": 0,
            "requests": 0,
            "cache_treffer": 0,
        }
        if not geocodes:
            log.warning(
                "Wetter: keine Stadion-Geocodes (configs/%s fehlt oder leer) — "
                "Phase uebersprungen, %d Kickoff-Spiel(e) ohne Wetter.",
                GEOCODES_FILENAME,
                len(games),
            )
            return summary
        if not games:
            log.info("Wetter: 0 Spiele mit Anstosszeit im Bestand — nichts zu holen.")
            return summary

        # Abruf-Plaene je (Verein, Quelle): Archive fuer Spiele aelter als
        # die ERA5-Verzoegerung, Forecast fuer juengere und kommende.
        today = cutoff.date()
        archive_limit = today - timedelta(days=ARCHIVE_DELAY_DAYS)
        # Forecast-Reichweite: forecast_days (max. 16) deckt den Stichtag
        # plus 15 Folgetage ab. Spiele dahinter jetzt zu planen wuerde nur
        # einen Cache-Eintrag ohne ihre Stunde schreiben, der den Abruf in
        # spaeteren Builds maskiert — sie werden uebersprungen (Logzeile).
        forecast_limit = today + timedelta(days=FORECAST_MAX_DAYS - 1)
        plans: dict[tuple[int, str], _ClubPlan] = {}
        beyond_window = 0
        missing_geocodes: dict[int, str | None] = {}
        for game_id, home_club_id, home_club_name, kickoff in games:
            if home_club_id is None:
                continue
            geocode = geocodes.get(int(home_club_id))
            if geocode is None:
                # Kein Geocode: Zeile fehlt (Vertrag), aber die Luecke wird
                # unten gesammelt einmal geloggt — nie stilles Fehlen.
                missing_geocodes.setdefault(int(home_club_id), home_club_name)
                continue
            if kickoff.date() > forecast_limit:
                beyond_window += 1
                continue
            kind = "archive" if kickoff.date() <= archive_limit else "forecast"
            plan = plans.setdefault(
                (geocode.club_id, kind), _ClubPlan(geocode=geocode, kind=kind, games=[])
            )
            plan.games.append((int(game_id), kickoff))
        if missing_geocodes:
            log.warning(
                "Wetter: %d Heimverein(e) mit Kickoff-Spielen ohne Geocode in "
                "configs/%s — deren Spiele bleiben ohne Wetter: %s",
                len(missing_geocodes),
                GEOCODES_FILENAME,
                ", ".join(
                    f"{club_id} ({name or 'ohne Name'})"
                    for club_id, name in sorted(missing_geocodes.items())
                ),
            )
        if beyond_window:
            log.info(
                "Wetter: %d Spiel(e) liegen ausserhalb des %d-Tage-"
                "Forecast-Fensters — Abruf erst in einem spaeteren Build.",
                beyond_window,
                FORECAST_MAX_DAYS,
            )

        # Cache-first je Stadion x Datumsbereich: Archive-Daten sind
        # unveraenderlich (nie neu abrufen, solange der Bereich abgedeckt
        # ist); der Forecast-Cache zaehlt nur am Berlin-Tag seines Abrufs
        # als Treffer (Prognosen aendern sich, Tages-TTL ueber ``geladen``).
        # Eintraege ohne response-Feld sind kein Treffer (Neuabruf).
        responses: dict[tuple[int, str], Any] = {}
        to_fetch: dict[str, list[_ClubPlan]] = {"archive": [], "forecast": []}
        for (club_id, kind), plan in sorted(plans.items()):
            cached = _read_cache(_cache_path(data_dir, kind, club_id))
            fresh = cached is not None and (
                _same_berlin_day(cached.get("geladen"), cutoff)
                if kind == "forecast"
                else _covers(cached, plan)
            )
            if fresh and cached.get("response") is not None:
                responses[(club_id, kind)] = cached["response"]
                summary["cache_treffer"] += 1
            else:
                to_fetch[kind].append(plan)

        throttle = throttle or Throttle(MIN_INTERVAL_S)
        for kind, pending in to_fetch.items():
            for offset in range(0, len(pending), BATCH_SIZE):
                batch = pending[offset : offset + BATCH_SIZE]
                url = (
                    _archive_url(batch)
                    if kind == "archive"
                    else _forecast_url(batch, today)
                )
                throttle.wait()
                summary["requests"] += 1
                log.info("Wetter: GET %s", url)
                try:
                    raw = fetch_json(url)
                except (OSError, ValueError, http.client.HTTPException) as exc:
                    # Netz-, Format- oder HTTP-Protokollfehler (z. B.
                    # IncompleteRead) degradieren nur das Wetter:
                    # die Spiele dieses Batches bleiben ohne Zeile.
                    log.warning(
                        "Wetter: Abruf fehlgeschlagen (%s) — %d Verein(e) "
                        "dieses Batches bleiben ohne Wetter.",
                        exc,
                        len(batch),
                    )
                    continue
                split = _split_batch_response(raw, len(batch))
                if split is None:
                    log.warning(
                        "Wetter: Antwort von Open-Meteo hat eine unerwartete "
                        "Struktur (kein Objekt/Array je Ort) — %d Verein(e) "
                        "bleiben ohne Wetter.",
                        len(batch),
                    )
                    continue
                for plan, response in zip(batch, split):
                    responses[(plan.geocode.club_id, kind)] = response
                    if kind == "archive" and not _archive_cacheable(response, plan):
                        # ERA5-Nachlauf: eine fuer alle angefragten Kickoff-
                        # Stunden wertlose Archive-Antwort nicht cachen —
                        # der unveraenderliche Cache wuerde sonst den
                        # Neuabruf im naechsten Build maskieren.
                        continue
                    _write_cache(
                        _cache_path(data_dir, kind, plan.geocode.club_id),
                        {
                            "club_id": plan.geocode.club_id,
                            "stadion": plan.geocode.stadion,
                            "lat": plan.geocode.lat,
                            "lon": plan.geocode.lon,
                            # Batch-Bereich: deckt den Plan-Bereich ab.
                            "start_date": min(p.start for p in batch).isoformat(),
                            "end_date": max(p.end for p in batch).isoformat(),
                            "geladen": cutoff.isoformat(),
                            "response": response,
                        },
                    )

        # Join Kickoff-Stunde -> Stundenwerte (timezone=UTC im Request:
        # hourly.time ist UTC, wie kickoff_utc). Fehlende Einzelwerte
        # bleiben NULL; Zeilen ganz ohne Wert entstehen nicht.
        rows: list[list[Any]] = []
        for (club_id, kind), plan in sorted(plans.items()):
            response = responses.get((club_id, kind))
            if response is None:
                continue
            lookup = _hourly_lookup(response)
            if lookup is None:
                log.warning(
                    "Wetter: Antwort fuer %s (%s) ohne dokumentierte "
                    "hourly-Struktur — Spiele bleiben ohne Wetter.",
                    plan.geocode.stadion,
                    kind,
                )
                continue
            quelle = QUELLE_ARCHIVE if kind == "archive" else QUELLE_FORECAST
            for game_id, kickoff in plan.games:
                stamp = kickoff.strftime("%Y-%m-%dT%H:00")
                values = lookup.get(stamp)
                if values is None:
                    continue  # Stunde nicht im Fenster (z. B. veralteter Forecast)
                temperatur = _as_number(values.get("temperature_2m"))
                niederschlag = _as_number(values.get("precipitation"))
                wind = _as_number(values.get("wind_speed_10m"))
                if temperatur is None and niederschlag is None and wind is None:
                    continue
                rows.append([game_id, temperatur, niederschlag, wind, quelle])
        if rows:
            con.executemany(
                "INSERT INTO stats.game_weather VALUES (?, ?, ?, ?, ?)", rows
            )
        summary["spiele_mit_wetter"] = len(rows)
        log.info(
            "Wetter: %d von %d Kickoff-Spielen mit Wetterwerten "
            "(%d Request(s), %d Cache-Treffer).",
            summary["spiele_mit_wetter"],
            summary["spiele_mit_kickoff"],
            summary["requests"],
            summary["cache_treffer"],
        )
        return summary
    except duckdb.Error as exc:
        raise SnapshotError(f"Wetter: Staging-DB-Fehler: {exc}") from exc
    finally:
        con.close()
