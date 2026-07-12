"""ClubElo (api.clubelo.com): free CSV API, no league/season constructor.

``read_by_date`` always returns ALL European clubs; the inventory queries one
fixed reference date per season (March 1st of the following year, mid-season)
and slices per target league via the ``league`` column (country + level
mapping, extended through configs/league_dict.json for GER_2).
"""

from __future__ import annotations

from collections.abc import Iterator

import polars as pl

from .base import CoverageUnit, FetchContext, SoccerdataAdapter, log


def season_reference_date(season: int) -> str:
    return f"{season + 1}-03-01"


class ClubEloAdapter(SoccerdataAdapter):
    def fetch(
        self, leagues: list[str], seasons: list[int], ctx: FetchContext
    ) -> Iterator[CoverageUnit]:
        import soccerdata as sd  # after prepare_soccerdata()

        reader = sd.ClubElo()
        self._apply_rate_limit(reader)
        spec = next((r for r in self.enabled_readers() if r.method == "read_by_date"), None)
        if spec is None:
            log.info("Quelle clubelo: read_by_date ist nicht aktiviert, nichts zu tun")
            return
        from .base import to_polars

        for season in seasons:
            date = season_reference_date(season)
            ctx.throttle.wait()
            ctx.budget.spend(1)
            log.info("Quelle clubelo: read_by_date(%s) fuer Saison %d", date, season)
            frame = to_polars(reader.read_by_date(date))
            if "league" not in frame.columns:
                yield CoverageUnit(spec.display_name, None, season, frame, spec.fields)
                continue
            for league in leagues:
                yield CoverageUnit(
                    spec.display_name,
                    league,
                    season,
                    frame.filter(pl.col("league") == league),
                    spec.fields,
                )
