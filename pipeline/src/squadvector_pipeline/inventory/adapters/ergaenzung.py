"""Ergaenzungsquellen (Sonderpfad): Open-Meteo, RSS-Feeds, GDELT.

Query- and coordinate-based endpoints without a league concept; the
inventory probes each endpoint with one small representative request
(GDELT stays disabled: the catalog documents persistent HTTP 429 blocks).
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections.abc import Iterator

import polars as pl

from ...brand import BROWSER_INVENTORY_USER_AGENT
from .base import CoverageUnit, FetchContext, InventoryError, SourceAdapter, log

USER_AGENT = BROWSER_INVENTORY_USER_AGENT

# Representative sample requests (Dortmund as stadium city, one past matchday)
GEOCODING_URL = (
    "https://geocoding-api.open-meteo.com/v1/search?name=Dortmund&count=1&language=de&format=json"
)
ARCHIVE_URL = (
    "https://archive-api.open-meteo.com/v1/archive?latitude=51.4926&longitude=7.4519"
    "&start_date=2024-08-24&end_date=2024-08-24"
    "&hourly=temperature_2m,precipitation,wind_speed_10m&timezone=Europe%2FBerlin"
)
KICKER_URL = "https://newsfeed.kicker.de/news/bundesliga"
SPORTSCHAU_URL = "https://www.sportschau.de/fussball/bundesliga/index~rss2.xml"
GOOGLE_NEWS_URL = (
    "https://news.google.com/rss/search?q="
    + urllib.parse.quote('"Bundesliga"')
    + "&hl=de&gl=DE&ceid=DE:de"
)


def _get(url: str, ctx: FetchContext) -> bytes:
    ctx.throttle.wait()
    ctx.budget.spend(1)
    log.info("Quelle ergaenzung: GET %s", url)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as resp:
        return resp.read()


def _rss_items(payload: bytes, with_source: bool = False, with_category: bool = False) -> pl.DataFrame:
    root = ET.fromstring(payload)
    rows = []
    for item in root.iter("item"):
        row = {
            "title": item.findtext("title"),
            "link": item.findtext("link"),
            "pub_date": item.findtext("pubDate"),
        }
        if with_source:
            row["source"] = item.findtext("source")
        if with_category:
            categories = [c.text for c in item.findall("category") if c.text]
            row["category"] = "; ".join(categories) if categories else None
        rows.append(row)
    return pl.from_dicts(rows) if rows else pl.DataFrame()


class ErgaenzungAdapter(SourceAdapter):
    def fetch(
        self, leagues: list[str], seasons: list[int], ctx: FetchContext
    ) -> Iterator[CoverageUnit]:
        for spec in self.enabled_readers():
            if spec.method == "open_meteo_geocoding":
                data = json.loads(_get(GEOCODING_URL, ctx))
                results = data.get("results") or []
                frame = pl.from_dicts(results) if results else pl.DataFrame()
            elif spec.method == "open_meteo_archive":
                data = json.loads(_get(ARCHIVE_URL, ctx))
                hourly = data.get("hourly", {})
                frame = pl.DataFrame(hourly) if hourly else pl.DataFrame()
                for key in ("latitude", "longitude"):
                    if key in data and frame.height > 0:
                        frame = frame.with_columns(pl.lit(data[key]).alias(key))
            elif spec.method == "kicker_rss":
                frame = _rss_items(_get(KICKER_URL, ctx), with_category=True)
            elif spec.method == "sportschau_rss":
                frame = _rss_items(_get(SPORTSCHAU_URL, ctx))
            elif spec.method == "google_news_rss":
                frame = _rss_items(_get(GOOGLE_NEWS_URL, ctx), with_source=True)
            else:
                raise InventoryError(
                    f"Quelle ergaenzung: unbekannte Reader-Methode '{spec.method}' in "
                    "configs/inventory.yaml."
                )
            yield CoverageUnit(spec.method, None, None, frame, spec.fields)
