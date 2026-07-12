"""Inventory run orchestration: sequential per source, error isolation,
cache-first evidence via cache directory snapshots (design note in the
spec: HTTP requests are not reliably countable through soccerdata, so the
repeat-run proof is 'no new or changed cache files plus drastically lower
runtime'). Overwritten files count as downloads: soccerdata reloads the
current season in place, a pure file count would miss that.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import duckdb

from .adapters.base import (
    FetchContext,
    InventoryError,
    SourceAdapter,
    diff_cache_snapshot,
    prepare_soccerdata,
    snapshot_cache_files,
)
from .report import ReportStore, coverage_rows, new_run_id, utc_now
from .throttle import BudgetExceeded, BudgetGuard, Throttle

log = logging.getLogger("squadvector.inventory")


@dataclass
class RunOutcome:
    run_id: str
    source: str
    status: str  # ok | fehler | budget_stopp
    message: str
    coverage_row_count: int
    requests: int
    new_cache_files: int
    overwritten_cache_files: int
    duration_s: float


def run_sources(
    source_names: list[str],
    *,
    registry: dict[str, SourceAdapter],
    config: dict,
    data_dir: Path,
    store: ReportStore,
    league: str | None = None,
    season: int | None = None,
) -> list[RunOutcome]:
    """Runs the given sources strictly sequentially with error isolation:
    a failing source becomes a report entry, the loop never aborts."""
    prepare_soccerdata(data_dir)
    default_seasons = list(config.get("seasons", {}).get("default", []))
    budgets = config.get("budgets", {}) or {}
    outcomes: list[RunOutcome] = []
    for name in source_names:
        adapter = registry[name]
        leagues = [league] if league else list(adapter.leagues)
        seasons = [season] if season is not None else default_seasons
        outcomes.append(
            run_single_source(
                adapter,
                leagues=leagues,
                seasons=seasons,
                budgets=budgets,
                data_dir=data_dir,
                store=store,
            )
        )
    return outcomes


def run_single_source(
    adapter: SourceAdapter,
    *,
    leagues: list[str],
    seasons: list[int],
    budgets: dict,
    data_dir: Path,
    store: ReportStore,
) -> RunOutcome:
    run_id = new_run_id()
    throttle = Throttle(adapter.throttle_seconds)
    budget_limit = budgets.get(adapter.budget_key) if adapter.budget_key else None
    budget = BudgetGuard(adapter.name, budget_limit)
    ctx = FetchContext(data_dir=data_dir, throttle=throttle, budget=budget)
    cache_dir = adapter.cache_path(data_dir)
    cache_before = snapshot_cache_files(cache_dir)
    started_at = utc_now()
    t0 = time.monotonic()
    status, message = "ok", ""
    collected: list[dict] = []

    def run_record(status: str, message: str, new_files: int, overwritten: int, duration: float) -> dict:
        return {
            "run_id": run_id,
            "source": adapter.name,
            "leagues": ", ".join(leagues),
            "seasons": ", ".join(str(s) for s in seasons),
            "status": status,
            "message": message,
            "requests": throttle.request_count,
            "requests_estimated": budget.estimated,
            "requests_file_based": budget.file_based,
            "new_cache_files": new_files,
            "overwritten_cache_files": overwritten,
            "duration_s": duration,
            "started_at": started_at,
            "finished_at": utc_now(),
        }

    log.info(
        "Quelle %s: Inventur startet (Ligen: %s, Saisons: %s)",
        adapter.name,
        ", ".join(leagues) or "keine",
        ", ".join(str(s) for s in seasons) or "keine",
    )
    try:
        for unit in adapter.fetch(leagues, seasons, ctx):
            rows = coverage_rows(
                unit.frame,
                unit.fields,
                run_id=run_id,
                source=adapter.name,
                league=unit.league,
                season=unit.season,
                reader=unit.reader,
            )
            collected.extend(rows)
    except BudgetExceeded as exc:
        status, message = "budget_stopp", str(exc)
        store.record_finding(
            run_id=run_id,
            source=adapter.name,
            probe="budget",
            befund=message,
            detail=f"verbrauch={budget.spent}, budget={budget.limit}",
        )
    except Exception as exc:  # noqa: BLE001 - Fehler-Isolation je Quelle (NFR-3)
        status = "fehler"
        message = f"{type(exc).__name__}: {exc}"
    except BaseException as exc:  # SIGINT & Co.: Abbruch protokollieren, dann weiterreichen
        duration = time.monotonic() - t0
        new_files, overwritten = diff_cache_snapshot(
            cache_before, snapshot_cache_files(cache_dir)
        )
        try:
            store.record_run(
                run_record(
                    "abbruch",
                    f"{type(exc).__name__}: Lauf abgebrochen",
                    new_files,
                    overwritten,
                    duration,
                )
            )
        except Exception:  # noqa: BLE001 - best effort, der Abbruch hat Vorrang
            log.warning(
                "Quelle %s: Abbruch-Eintrag konnte nicht geschrieben werden", adapter.name
            )
        raise

    duration = time.monotonic() - t0
    new_files, overwritten = diff_cache_snapshot(cache_before, snapshot_cache_files(cache_dir))
    try:
        store.record_coverage(collected)
        store.record_run(run_record(status, message, new_files, overwritten, duration))
    except (duckdb.Error, InventoryError) as exc:
        # Report-Persistenz darf die Schleife ueber weitere Quellen nicht stoppen.
        log.error(
            "Quelle %s: Coverage/Lauf-Protokoll konnte nicht gespeichert werden: %s",
            adapter.name,
            exc,
        )
        status = "fehler"
        message = f"Report-Persistenz fehlgeschlagen: {exc}"

    if status == "ok":
        log.info(
            "Quelle %s: %d Coverage-Zeilen, %d direkte Requests, %d neue, "
            "%d ueberschriebene Cache-Dateien, %.1fs",
            adapter.name,
            len(collected),
            throttle.request_count,
            new_files,
            overwritten,
            duration,
        )
        if new_files == 0 and overwritten == 0:
            log.info(
                "Quelle %s: Cache-Treffer, keine neuen oder ueberschriebenen "
                "Cache-Dateien, Lauf kam aus dem Bestand",
                adapter.name,
            )
    else:
        log.warning("Quelle %s: Lauf endet mit Status '%s': %s", adapter.name, status, message)

    return RunOutcome(
        run_id=run_id,
        source=adapter.name,
        status=status,
        message=message,
        coverage_row_count=len(collected),
        requests=throttle.request_count,
        new_cache_files=new_files,
        overwritten_cache_files=overwritten,
        duration_s=duration,
    )
