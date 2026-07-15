"""The two mandatory verifications (FR-44, AR-21).

1. Sofascore heatmap endpoint: real request via curl_cffi (impersonate
   chrome), documents availability, structure and league coverage.
2. Transfermarkt game_ids for upcoming matchdays: cheapest really available
   route is the R2 direct download of ``games.csv.gz`` from
   dcaribou/transfermarkt-datasets (CC0, 1 request, cache-first). The hosted
   transfermarkt-api test instance offers no schedule endpoint, self-hosting
   stays deferred — the route choice is documented in the finding.

A negative finding is a valid result; it is recorded, not raised. A probe
that fails technically (network, corrupt payload) records a German finding
"Verprobung fehlgeschlagen: ..." plus runs status ``fehler`` — no traceback.
"""

from __future__ import annotations

import gzip
import io
import json
import logging
import time
import urllib.request
import zlib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl

from ..brand import INVENTORY_USER_AGENT
from .report import ReportStore, new_run_id, utc_now
from .throttle import BudgetGuard, Throttle

log = logging.getLogger("squadvector.inventory")

SOFASCORE_BASE = "https://api.sofascore.com/api/v1"
# uniqueTournament-IDs laut Katalog (EN-Region-Config, live enumeriert)
HEATMAP_LEAGUES = [("GER-Bundesliga", 35), ("ENG-Premier League", 17)]
HEATMAP_REQUEST_CAP = 9  # einstellige Request-Zahl laut Spec
# Worst Case je Liga: 1 seasons + bis zu 3 events/last + lineups + heatmap
HEATMAP_LEAGUE_RESERVE = 6

R2_GAMES_URL = (
    "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data/games.csv.gz"
)
TARGET_COMPETITIONS = ["GB1", "ES1", "L1", "IT1", "FR1"]


@dataclass
class ProbeOutcome:
    probe: str
    source: str
    befund: str
    requests: int
    duration_s: float
    status: str = "ok"


def _sofascore_get(
    session, url: str, throttle: Throttle, budget: BudgetGuard, allow_404: bool = False
):
    throttle.wait()
    budget.spend(1)
    log.info("Probe: GET %s", url)
    response = session.get(url, timeout=30)
    if allow_404 and response.status_code == 404:
        # z. B. events/last einer noch nicht gestarteten Saison oder
        # Spieler ohne Heatmap
        return None
    response.raise_for_status()
    return response.json()


def probe_heatmap(data_dir: Path, store: ReportStore, config: dict) -> ProbeOutcome:
    from curl_cffi import requests as curl_requests

    run_id = new_run_id()
    started_at = utc_now()
    t0 = time.monotonic()
    budgets = config.get("budgets", {}) or {}
    throttle = Throttle(1.0)
    budget = BudgetGuard("sofascore", budgets.get("sofascore"))
    session = curl_requests.Session(impersonate="chrome")

    league_results: list[str] = []
    details: list[dict] = []
    available_any = False
    error_count = 0
    for league, utid in HEATMAP_LEAGUES:
        if throttle.request_count + HEATMAP_LEAGUE_RESERVE > HEATMAP_REQUEST_CAP:
            league_results.append(
                f"{league}: nicht verprobt (Request-Obergrenze {HEATMAP_REQUEST_CAP} "
                f"erreicht, Worst-Case-Reserve {HEATMAP_LEAGUE_RESERVE} Requests je Liga)"
            )
            continue
        try:
            seasons = (
                _sofascore_get(
                    session,
                    f"{SOFASCORE_BASE}/unique-tournament/{utid}/seasons",
                    throttle,
                    budget,
                )
                or {}
            ).get("seasons", [])
            # Zweitneueste Saison zuerst: die neueste ist im Sommer meist noch
            # nicht gestartet (events/last liefert dann 404).
            candidates = seasons[1:2] + seasons[0:1] + seasons[2:3]
            event = None
            for season in candidates:
                if throttle.request_count >= HEATMAP_REQUEST_CAP:
                    break
                payload = (
                    _sofascore_get(
                        session,
                        f"{SOFASCORE_BASE}/unique-tournament/{utid}/season/{season['id']}"
                        "/events/last/0",
                        throttle,
                        budget,
                        allow_404=True,
                    )
                    or {}
                )
                finished = [
                    e
                    for e in payload.get("events", [])
                    if e.get("status", {}).get("code") == 100
                ]
                if finished:
                    event = finished[-1]
                    break
            if event is None:
                league_results.append(f"{league}: kein beendetes Spiel gefunden")
                continue
            if throttle.request_count + 2 > HEATMAP_REQUEST_CAP:
                league_results.append(
                    f"{league}: Cap erreicht (Request-Obergrenze {HEATMAP_REQUEST_CAP}, "
                    "lineups+heatmap brauchen 2 weitere Requests)"
                )
                continue
            lineups = (
                _sofascore_get(
                    session,
                    f"{SOFASCORE_BASE}/event/{event['id']}/lineups",
                    throttle,
                    budget,
                )
                or {}
            )
            candidates_players = [
                p.get("player")
                for p in lineups.get("home", {}).get("players", [])
                if p.get("player")
            ]
            player = None
            points: list = []
            attempts = 0
            # 404 auf die Spieler-Heatmap: naechsten Spieler versuchen
            # (max. 2 Versuche, jeder zaehlt gegen das Cap), erst dann
            # Negativ-Ergebnis fuer das Spiel.
            for candidate in candidates_players[:2]:
                if throttle.request_count + 1 > HEATMAP_REQUEST_CAP:
                    break
                attempts += 1
                heat = _sofascore_get(
                    session,
                    f"{SOFASCORE_BASE}/event/{event['id']}/player/{candidate['id']}/heatmap",
                    throttle,
                    budget,
                    allow_404=True,
                )
                if heat is None:
                    continue
                player = candidate
                points = heat.get("heatmap") or []
                break
            if player is None:
                league_results.append(
                    f"{league}: keine Spieler-Heatmap fuer Event {event['id']} erreichbar "
                    f"({attempts} Spieler versucht)"
                )
                details.append(
                    {"league": league, "event_id": event["id"], "error": "heatmap nicht erreichbar"}
                )
                continue
            keys = sorted(points[0].keys()) if points else []
            available = bool(points)
            available_any = available_any or available
            flag = event.get("hasEventPlayerHeatMap")
            league_results.append(
                f"{league}: {'verfuegbar' if available else 'NICHT verfuegbar'}, "
                f"Event {event['id']} ({event.get('slug', '?')}), "
                f"Spieler {player['id']} ({player.get('shortName', '?')}), "
                f"{len(points)} Punkte, Struktur heatmap[].{{{', '.join(keys)}}} auf 100x100-Raster"
                + (f", Event-Flag hasEventPlayerHeatMap={flag}" if flag is not None else "")
            )
            details.append(
                {
                    "league": league,
                    "unique_tournament_id": utid,
                    "event_id": event["id"],
                    "player_id": player["id"],
                    "points": len(points),
                    "keys": keys,
                }
            )
        except Exception as exc:  # noqa: BLE001 - Negativ-Befund ist gueltiges Ergebnis
            error_count += 1
            league_results.append(f"{league}: Fehler bei der Verprobung ({type(exc).__name__}: {exc})")
            details.append({"league": league, "error": str(exc)})

    status = "fehler" if error_count == len(HEATMAP_LEAGUES) else "ok"
    befund = (
        ("Sofascore-Heatmap-Endpoint verfuegbar. " if available_any else "Sofascore-Heatmap-Endpoint NICHT bestaetigt. ")
        + "Endpoint: GET event/{id}/player/{playerId}/heatmap (Match-Heatmap, rohe Beruehrungs-"
        "Koordinaten x/y auf 100x100-Raster, 1 Request pro Spieler und Spiel). "
        + " | ".join(league_results)
        + " | Liga-Abdeckung: verprobt fuer Bundesliga und Premier League; laut Katalog ist die "
        "Raw-API fuer praktisch jede Liga ueber ihre uniqueTournament-ID erreichbar, Coverage je "
        "Spiel vorab pruefbar ueber das Flag hasEventPlayerHeatMap in GET event/{id}. Fuer "
        "Saison-Profile ist die Season-Heatmap (gerastert, 1 Request) die billigere Route."
    )
    if status == "fehler":
        befund = "Verprobung fehlgeschlagen: alle Ligen scheiterten mit Fehlern. " + befund
    duration = time.monotonic() - t0
    store.record_finding(
        run_id=run_id, source="sofascore", probe="heatmap", befund=befund, detail=json.dumps(details)
    )
    store.record_run(
        {
            "run_id": run_id,
            "source": "sofascore",
            "leagues": ", ".join(name for name, _ in HEATMAP_LEAGUES),
            "seasons": None,
            "status": status,
            "message": "Heatmap-Verprobung (Sofascore Raw-API via curl_cffi)",
            "requests": throttle.request_count,
            "new_cache_files": 0,
            "duration_s": duration,
            "started_at": started_at,
            "finished_at": utc_now(),
        }
    )
    return ProbeOutcome("heatmap", "sofascore", befund, throttle.request_count, duration, status)


def _download_games(target: Path, throttle: Throttle, budget: BudgetGuard) -> str:
    """Atomic download (.part, then rename); returns the Last-Modified header."""
    throttle.wait()
    budget.spend(1)
    log.info("Probe: GET %s", R2_GAMES_URL)
    request = urllib.request.Request(
        R2_GAMES_URL, headers={"User-Agent": INVENTORY_USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=180) as resp:
        payload = resp.read()
        last_modified = resp.headers.get("Last-Modified", "unbekannt")
    part = target.with_suffix(target.suffix + ".part")
    part.write_bytes(payload)
    part.rename(target)
    (target.parent / "games.csv.gz.meta.json").write_text(
        json.dumps({"url": R2_GAMES_URL, "last_modified": last_modified, "geladen": str(utc_now())})
    )
    return last_modified


def probe_tm_game_ids(data_dir: Path, store: ReportStore, config: dict) -> ProbeOutcome:
    run_id = new_run_id()
    started_at = utc_now()
    t0 = time.monotonic()
    budgets = config.get("budgets", {}) or {}
    # Drossel und Budget-Key kommen aus configs/inventory.yaml (Quelle
    # transfermarkt), keine duplizierten Konstanten; Floor 1.0 bleibt bindend.
    tm_cfg = (config.get("sources", {}) or {}).get("transfermarkt", {}) or {}
    throttle = Throttle(max(1.0, float(tm_cfg.get("throttle_seconds", 1.5))))
    budget_key = tm_cfg.get("budget", "transfermarkt_api")
    budget = BudgetGuard("transfermarkt_api", budgets.get(budget_key))

    target = data_dir / "raw" / "transfermarkt" / "probe" / "games.csv.gz"
    target.parent.mkdir(parents=True, exist_ok=True)
    files_written = 0
    status = "ok"
    detail: str | None = None
    try:
        if target.exists():
            route = f"lokaler Bestand {target} (Cache-Treffer, 0 Requests)"
        else:
            last_modified = _download_games(target, throttle, budget)
            files_written += 2  # games.csv.gz + Meta-Datei
            route = f"R2-Direktdownload games.csv.gz (Last-Modified: {last_modified}, 1 Request)"
        try:
            raw = gzip.decompress(target.read_bytes())
        except (gzip.BadGzipFile, EOFError, zlib.error):
            # Korrupter lokaler Bestand: loeschen und genau einmal neu laden.
            log.warning("Probe: %s ist korrupt, lade einmal neu", target)
            target.unlink()
            last_modified = _download_games(target, throttle, budget)
            files_written += 2
            route = (
                "R2-Direktdownload games.csv.gz nach korruptem lokalem Bestand "
                f"(Last-Modified: {last_modified})"
            )
            raw = gzip.decompress(target.read_bytes())

        games = pl.read_csv(
            io.BytesIO(raw),
            infer_schema_length=10000,
            try_parse_dates=True,
        )
        if games.schema["date"] != pl.Date:
            # Datums-Guard: als String eingelesene Datumsspalte tolerant parsen
            # (ISO-Format des Datensatzes; unparsebare Werte werden NULL).
            games = games.with_columns(
                pl.col("date").cast(pl.Utf8).str.to_date(format="%Y-%m-%d", strict=False)
            )
        today = date.today()
        max_date = games.get_column("date").max()
        upcoming = games.filter(pl.col("date") > today)
        upcoming_total = upcoming.height
        upcoming_target = upcoming.filter(
            pl.col("competition_id").is_in(TARGET_COMPETITIONS)
        ).height

        route_doc = (
            f"Route: {route}; guenstigste real verfuegbare Route laut Katalog Abschnitt 10 "
            "(dcaribou/transfermarkt-datasets, CC0). Die gehostete transfermarkt-api-Testinstanz "
            "(2 Requests/3s) bietet keinen Spielplan-/games-Endpoint, ihr Self-Hosting bleibt deferred."
        )
        if upcoming_target > 0:
            befund = (
                f"Transfermarkt-game_ids fuer kommende Spieltage VERFUEGBAR: {upcoming_target} "
                f"kommende Spiele der Ziel-Ligen ({', '.join(TARGET_COMPETITIONS)}), "
                f"{upcoming_total} insgesamt (Stichtag {today}, Datenstand games max(date)={max_date}). "
                + route_doc
            )
        else:
            befund = (
                f"Transfermarkt-game_ids fuer kommende Spieltage NICHT verfuegbar: 0 kommende Spiele "
                f"der Ziel-Ligen ({', '.join(TARGET_COMPETITIONS)}), {upcoming_total} kommende Spiele "
                f"insgesamt; Datenstand der games-Tabelle endet bei max(date)={max_date} "
                f"(Stichtag {today}; Scrape-Pipeline laut Katalog seit 2026-06-30 teilweise rot). "
                "Vermerk: Surrogate-Key vor der Vorhersage-Baustufe noetig (Surrogate-game_key mit "
                "spaeterem Transfermarkt-Merge). " + route_doc
            )
        detail = json.dumps(
            {
                "stichtag": str(today),
                "max_date": str(max_date),
                "kommende_gesamt": upcoming_total,
                "kommende_ziel_ligen": upcoming_target,
                "zeilen_games": games.height,
            }
        )
    except Exception as exc:  # noqa: BLE001 - Befund statt Traceback (Fehler-Isolation)
        status = "fehler"
        befund = f"Verprobung fehlgeschlagen: {type(exc).__name__}: {exc}"
        log.warning("Probe tm-game-ids: %s", befund)

    duration = time.monotonic() - t0
    store.record_finding(
        run_id=run_id,
        source="transfermarkt",
        probe="tm-game-ids",
        befund=befund,
        detail=detail,
    )
    store.record_run(
        {
            "run_id": run_id,
            "source": "transfermarkt",
            "leagues": ", ".join(TARGET_COMPETITIONS),
            "seasons": None,
            "status": status,
            "message": "game_id-Verprobung kommender Spieltage" if status == "ok" else befund,
            "requests": throttle.request_count,
            "new_cache_files": files_written,
            "duration_s": duration,
            "started_at": started_at,
            "finished_at": utc_now(),
        }
    )
    return ProbeOutcome(
        "tm-game-ids", "transfermarkt", befund, throttle.request_count, duration, status
    )
