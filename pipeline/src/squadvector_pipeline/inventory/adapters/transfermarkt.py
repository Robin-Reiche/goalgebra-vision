"""Transfermarkt via dcaribou/transfermarkt-datasets (Sonderpfad, CC0).

Reads the versioned local dataset copy under
``$DATA_DIR/raw/transfermarkt/player-scores`` (Kaggle version / R2 dump,
frozen source state referenced by the manifest later). No scraping here;
the live transfermarkt-api test instance is only used by the tm-game-ids
probe, self-hosting stays deferred (catalog paragraph 10).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import polars as pl

from .base import CoverageUnit, FetchContext, InventoryError, SourceAdapter

DATASET_HINT = (
    "Transfermarkt-Datensatz fehlt. Einmalig versioniert ablegen unter "
    "$DATA_DIR/raw/transfermarkt/player-scores/ (CSV-Dateien). Quellen laut "
    "Katalog: kagglehub.dataset_download('davidcariboo/player-scores') oder "
    "R2-Direktdownload (transfermarkt-datasets.zip). Ein lokaler kagglehub-"
    "Bestand (Version 671) liegt ggf. unter "
    "~/.cache/kagglehub/datasets/davidcariboo/player-scores/versions/671/."
)

# Tables that carry no league/season scope: inventoried globally.
GLOBAL_TABLES = {"players", "player_valuations", "transfers", "competitions"}
# Tables joined to games via game_id for league/season scoping.
GAME_SCOPED_TABLES = {"appearances", "game_lineups", "game_events"}


class TransfermarktAdapter(SourceAdapter):
    def dataset_dir(self, data_dir: Path) -> Path:
        return data_dir / "raw" / "transfermarkt" / "player-scores"

    def cache_path(self, data_dir: Path) -> Path:
        return data_dir / "raw" / "transfermarkt"

    def _table(self, base: Path, name: str) -> pl.LazyFrame:
        path = base / f"{name}.csv"
        if not path.exists():
            raise InventoryError(f"Tabelle {name}.csv fehlt im Datensatz ({path}). {DATASET_HINT}")
        return pl.scan_csv(path, infer_schema_length=10000)

    def fetch(
        self, leagues: list[str], seasons: list[int], ctx: FetchContext
    ) -> Iterator[CoverageUnit]:
        base = self.dataset_dir(ctx.data_dir)
        if not base.exists():
            raise InventoryError(DATASET_HINT)
        competition_ids: dict[str, str] = self.extra.get("competition_ids", {})
        specs = {r.method: r for r in self.enabled_readers()}

        for name in sorted(GLOBAL_TABLES):
            if name in specs:
                frame = self._table(base, name).collect()
                yield CoverageUnit(name, None, None, frame, specs[name].fields)

        if "clubs" in specs:
            clubs = self._table(base, "clubs").collect()
            for league, comp_id in competition_ids.items():
                if league not in leagues:
                    continue
                yield CoverageUnit(
                    "clubs",
                    league,
                    None,
                    clubs.filter(pl.col("domestic_competition_id") == comp_id),
                    specs["clubs"].fields,
                )

        if "games" not in specs:
            return
        games = self._table(base, "games")
        for league in leagues:
            comp_id = competition_ids.get(league)
            for season in seasons:
                if comp_id is None:
                    games_ls = pl.DataFrame()
                else:
                    games_ls = games.filter(
                        (pl.col("competition_id") == comp_id) & (pl.col("season") == season)
                    ).collect()
                yield CoverageUnit("games", league, season, games_ls, specs["games"].fields)
                game_ids = (
                    games_ls.get_column("game_id")
                    if "game_id" in getattr(games_ls, "columns", [])
                    else pl.Series("game_id", [], dtype=pl.Int64)
                )
                for name in sorted(GAME_SCOPED_TABLES):
                    if name not in specs:
                        continue
                    scoped = (
                        self._table(base, name)
                        .filter(pl.col("game_id").is_in(game_ids))
                        .collect()
                    )
                    yield CoverageUnit(name, league, season, scoped, specs[name].fields)
