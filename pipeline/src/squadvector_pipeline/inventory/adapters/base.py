"""Adapter contract for inventory sources.

One lean base class (no plugin framework): soccerdata-backed sources share
``SoccerdataAdapter``; special paths (statsbomb, transfermarkt, reep,
ergaenzung) subclass ``SourceAdapter`` directly and override ``fetch``.

NULL convention at the ingest edge: pandas frames are converted with
``nan_to_null=True`` — every value outside the source coverage arrives as
NULL in Polars, never as 0.
"""

from __future__ import annotations

import logging
import os
import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from squadvector_core.config import get_configs_dir

from ..throttle import BudgetGuard, Throttle

log = logging.getLogger("squadvector.inventory")

CHROME_PATH = "/usr/bin/google-chrome"


class InventoryError(Exception):
    """Source-level error with a German, actionable message (report entry)."""


@dataclass(frozen=True)
class ReaderSpec:
    method: str
    fields: tuple[str, ...]
    enabled: bool = True
    kwargs: dict = field(default_factory=dict)
    note: str | None = None

    @property
    def display_name(self) -> str:
        if self.kwargs:
            args = ",".join(str(v) for v in self.kwargs.values())
            return f"{self.method}[{args}]"
        return self.method


@dataclass
class CoverageUnit:
    """One frame scoped to (reader, league, season) with its core fields."""

    reader: str
    league: str | None
    season: int | None
    frame: pl.DataFrame
    fields: tuple[str, ...]


@dataclass
class FetchContext:
    data_dir: Path
    throttle: Throttle
    budget: BudgetGuard


def _flatten_column(col) -> str:
    """FBref MultiIndex column ('Playing Time', 'MP') -> 'Playing Time/MP'."""
    if isinstance(col, tuple):
        return "/".join(str(p) for p in col if str(p) != "").rstrip("/")
    return str(col)


def to_polars(pandas_frame) -> pl.DataFrame:
    """Ingest edge pandas -> Polars: index levels become columns, NaN -> NULL.

    soccerdata-FBref readers return MultiIndex COLUMNS; they are flattened to
    'Level0/Level1' BEFORE reset_index, so identity index levels (league,
    season, ...) keep their plain names instead of becoming "('league', '')".
    """
    df = pandas_frame
    if any(isinstance(c, tuple) for c in df.columns):
        df = df.copy(deep=False)
        df.columns = [_flatten_column(c) for c in df.columns]
    df = df.reset_index()
    # Duplicate column names (index level vs column) would break Polars.
    df = df.loc[:, ~df.columns.duplicated()]
    df.columns = [str(c) for c in df.columns]
    try:
        return pl.from_pandas(df, nan_to_null=True)
    except (TypeError, ValueError, pl.exceptions.ComputeError):
        # Arrow lehnt gemischttypige object-Spalten ab: auf String casten,
        # NaN/None bleiben NULL, dann erneut versuchen.
        df = df.copy()
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].astype("string")
        return pl.from_pandas(df, nan_to_null=True)


def snapshot_cache_files(path: Path | None) -> dict[str, tuple[int, int]]:
    """Path -> (mtime_ns, size) of every cache file; ``.git`` trees excluded.

    Basis for the cache-first proof: a repeat run must produce neither new
    nor changed files (soccerdata overwrites current-season files in place,
    a pure file COUNT would miss that).
    """
    if path is None or not path.exists():
        return {}
    snapshot: dict[str, tuple[int, int]] = {}
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            file_path = Path(root) / name
            try:
                stat = file_path.stat()
            except OSError:
                continue
            snapshot[str(file_path)] = (stat.st_mtime_ns, stat.st_size)
    return snapshot


def diff_cache_snapshot(
    before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]
) -> tuple[int, int]:
    """(new, overwritten): files that appeared vs. files changed in place."""
    new = sum(1 for key in after if key not in before)
    overwritten = sum(1 for key, sig in after.items() if key in before and before[key] != sig)
    return new, overwritten


def season_code_to_start_year(code: str) -> int | None:
    """soccerdata season code ('2122') -> start year integer (2021)."""
    code = str(code)
    if len(code) == 4 and code.isdigit():
        start = int(code[:2])
        return 1900 + start if start > 50 else 2000 + start
    return None


def prepare_soccerdata(data_dir: Path) -> Path:
    """Points SOCCERDATA_DIR at ``$DATA_DIR/raw`` and syncs the versioned configs.

    Must run before the first ``import soccerdata`` in this process:
    soccerdata reads SOCCERDATA_DIR at import time. The versioned
    ``configs/league_dict.json`` and ``configs/teamname_replacements.json``
    are the source of truth and get copied into the soccerdata config dir.
    """
    raw = data_dir / "raw"
    config_dir = raw / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    os.environ["SOCCERDATA_DIR"] = str(raw)
    for name in ("league_dict.json", "teamname_replacements.json"):
        src = get_configs_dir() / name
        if src.exists():
            shutil.copyfile(src, config_dir / name)
    return raw


class SourceAdapter:
    """Declares readers, core fields, throttle and budget for one source."""

    def __init__(self, name: str, cfg: dict) -> None:
        self.name = name
        self.kind: str = cfg.get("kind", name)
        # Bindende Untergrenze (NFR-2): FBref 7s, sonst 1s. Config kann nur
        # verschaerfen, nie unterschreiten.
        throttle_floor = 7.0 if name == "fbref" else 1.0
        self.throttle_seconds: float = max(
            throttle_floor, float(cfg.get("throttle_seconds", 1.0))
        )
        self.requires_browser: bool = bool(cfg.get("requires_browser", False))
        self.budget_key: str | None = cfg.get("budget")
        self.leagues: list[str] = list(cfg.get("leagues", []))
        self.cache_dir: str | None = cfg.get("cache_dir")
        self.reader_class: str | None = cfg.get("reader_class")
        self.extra: dict = cfg
        self.readers: list[ReaderSpec] = [
            ReaderSpec(
                method=r["method"],
                fields=tuple(r.get("fields", [])),
                enabled=bool(r.get("enabled", True)),
                kwargs=dict(r.get("kwargs", {})),
                note=r.get("note"),
            )
            for r in cfg.get("readers", [])
        ]

    def enabled_readers(self) -> list[ReaderSpec]:
        return [r for r in self.readers if r.enabled]

    def cache_path(self, data_dir: Path) -> Path | None:
        """Directory whose file count proves cache-first behaviour."""
        if self.cache_dir:
            return data_dir / "raw" / "data" / self.cache_dir
        return data_dir / "raw" / self.name

    def fetch(
        self, leagues: list[str], seasons: list[int], ctx: FetchContext
    ) -> Iterator[CoverageUnit]:
        raise NotImplementedError


class SoccerdataAdapter(SourceAdapter):
    """Generic soccerdata reader adapter: one reader instance per run,
    strictly sequential, cache-first via SOCCERDATA_DIR."""

    def build_reader(self, leagues: list[str], seasons: list[int]):
        import soccerdata as sd  # after prepare_soccerdata()

        reader_cls = getattr(sd, self.reader_class, None) if self.reader_class else None
        if reader_cls is None:
            raise InventoryError(
                f"Quelle {self.name}: reader_class '{self.reader_class}' existiert "
                "nicht in soccerdata. configs/inventory.yaml pruefen."
            )
        kwargs: dict = {"leagues": leagues, "seasons": seasons}
        if self.requires_browser:
            chrome = os.environ.get("SQUADVECTOR_CHROME") or CHROME_PATH
            if not Path(chrome).exists():
                raise InventoryError(
                    f"Quelle {self.name} braucht einen Browser, aber unter {chrome} "
                    "liegt kein Chrome. Google Chrome installieren oder den Pfad "
                    "ueber die Umgebungsvariable SQUADVECTOR_CHROME setzen."
                )
            kwargs["path_to_browser"] = chrome
            # headless nur setzen, wenn die Quelle es in inventory.yaml explizit
            # konfiguriert: der Fork-Default je Reader gilt (WhoScored blockt
            # headless bewusst).
            if "headless" in self.extra:
                kwargs["headless"] = bool(self.extra["headless"])
        reader = reader_cls(**kwargs)
        self._apply_rate_limit(reader)
        return reader

    def _apply_rate_limit(self, reader) -> None:
        # Binding lower bound on top of soccerdata's own delay; never reduce.
        current = float(getattr(reader, "rate_limit", 0) or 0)
        reader.rate_limit = max(current, self.throttle_seconds)
        log.info(
            "Quelle %s: Reader-Drossel %.1fs je Request (soccerdata-intern)",
            self.name,
            reader.rate_limit,
        )

    def fetch(
        self, leagues: list[str], seasons: list[int], ctx: FetchContext
    ) -> Iterator[CoverageUnit]:
        reader = self.build_reader(leagues, seasons)
        cache_dir = self.cache_path(ctx.data_dir)
        for spec in self.enabled_readers():
            # Konservative Schaetzung VOR dem Call: ein Reader-Aufruf kostet
            # ~1 HTTP-Request je Liga+Saison, nicht 1. Bei Ueberschreitung
            # stoppt der Quell-Lauf, bevor der Call startet.
            estimate = max(1, len(leagues) * len(seasons))
            ctx.budget.spend(estimate)
            ctx.throttle.wait()
            log.info(
                "Quelle %s: rufe %s ab (Schaetzung %d Request(s))",
                self.name,
                spec.display_name,
                estimate,
            )
            before = snapshot_cache_files(cache_dir)
            frame = to_polars(getattr(reader, spec.method)(**spec.kwargs))
            new, overwritten = diff_cache_snapshot(before, snapshot_cache_files(cache_dir))
            # Realen Verbrauch (Cache-Datei-Delta) nachbuchen, wenn er die
            # Schaetzung uebersteigt.
            ctx.budget.book_file_based(estimate, new + overwritten)
            yield from self.split_units(spec, frame, leagues, seasons)

    def split_units(
        self,
        spec: ReaderSpec,
        frame: pl.DataFrame,
        leagues: list[str],
        seasons: list[int],
    ) -> Iterator[CoverageUnit]:
        """Splits a frame into league x season units where possible."""
        has_league = "league" in frame.columns
        has_season = "season" in frame.columns
        if not has_league:
            yield CoverageUnit(spec.display_name, None, None, frame, spec.fields)
            return
        for league in leagues:
            league_frame = frame.filter(pl.col("league") == league)
            if not has_season:
                yield CoverageUnit(spec.display_name, league, None, league_frame, spec.fields)
                continue
            for season in seasons:
                season_frame = league_frame.filter(
                    pl.col("season")
                    .cast(pl.Utf8)
                    .map_elements(season_code_to_start_year, return_dtype=pl.Int64)
                    == season
                )
                yield CoverageUnit(spec.display_name, league, season, season_frame, spec.fields)
