"""StatsBomb Open Data via a local mirror (Sonderpfad).

The catalog recommends mirroring the open-data repo once instead of trusting
statsbombpy's requests_cache. The adapter therefore reads
``$DATA_DIR/raw/statsbomb/open-data/data`` directly (no statsbombpy
dependency) and reports a clear German error entry when the mirror is
missing. Bundesliga coverage is Bayer Leverkusen only (catalog).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import polars as pl

from .base import CoverageUnit, FetchContext, InventoryError, SourceAdapter, log

MIRROR_HINT = (
    "StatsBomb-Spiegel fehlt. Einmalig lokal spiegeln (ca. 5 GB): "
    "git clone https://github.com/statsbomb/open-data "
    "$DATA_DIR/raw/statsbomb/open-data"
)

# Target league -> (country_name, competition_name) in competitions.json
COMPETITION_MAP = {
    "ENG-Premier League": ("England", "Premier League"),
    "ESP-La Liga": ("Spain", "La Liga"),
    "GER-Bundesliga": ("Germany", "1. Bundesliga"),
    "ITA-Serie A": ("Italy", "Serie A"),
    "FRA-Ligue 1": ("France", "Ligue 1"),
}


def _season_start_year(season_name: str) -> int | None:
    head = str(season_name).split("/")[0]
    return int(head) if head.isdigit() else None


class StatsBombAdapter(SourceAdapter):
    def mirror_dir(self, data_dir: Path) -> Path:
        return data_dir / "raw" / "statsbomb" / "open-data" / "data"

    def cache_path(self, data_dir: Path) -> Path:
        return data_dir / "raw" / "statsbomb"

    def fetch(
        self, leagues: list[str], seasons: list[int], ctx: FetchContext
    ) -> Iterator[CoverageUnit]:
        mirror = self.mirror_dir(ctx.data_dir)
        competitions_file = mirror / "competitions.json"
        if not competitions_file.exists():
            raise InventoryError(MIRROR_HINT)

        competitions = json.loads(competitions_file.read_text())
        comp_frame = pl.from_dicts(competitions) if competitions else pl.DataFrame()
        specs = {r.method: r for r in self.enabled_readers()}

        if "competitions" in specs:
            yield CoverageUnit(
                "competitions", None, None, comp_frame, specs["competitions"].fields
            )

        if "matches" not in specs:
            return
        matches_spec = specs["matches"]
        for league in leagues:
            mapping = COMPETITION_MAP.get(league)
            for season in seasons:
                frame = pl.DataFrame()
                if mapping is not None:
                    row = [
                        c
                        for c in competitions
                        if c.get("country_name") == mapping[0]
                        and c.get("competition_name") == mapping[1]
                        and _season_start_year(c.get("season_name", "")) == season
                    ]
                    if row:
                        comp = row[0]
                        matches_file = (
                            mirror
                            / "matches"
                            / str(comp["competition_id"])
                            / f"{comp['season_id']}.json"
                        )
                        if matches_file.exists():
                            payload = json.loads(matches_file.read_text())
                            frame = pl.from_dicts(payload) if payload else pl.DataFrame()
                        else:
                            log.info(
                                "statsbomb: matches-Datei fehlt im Spiegel: %s",
                                matches_file,
                            )
                yield CoverageUnit("matches", league, season, frame, matches_spec.fields)
