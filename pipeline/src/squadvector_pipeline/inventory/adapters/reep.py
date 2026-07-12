"""reep entity register (Sonderpfad): CSV flatfiles from GitHub raw.

Cache-first: files are downloaded exactly once into
``$DATA_DIR/raw/reep/`` (versioned primary store) and re-read from there.
Loaded with all-string schema so leading zeros and slug IDs survive
(catalog: dtype=str, keep_default_na=False); empty fields become NULL in
Polars, which is exactly the NULL-not-0 convention for coverage counting.
"""

from __future__ import annotations

import urllib.request
from collections.abc import Iterator
from pathlib import Path

import polars as pl

from .base import CoverageUnit, FetchContext, InventoryError, SourceAdapter, log

BASE_URL = "https://raw.githubusercontent.com/withqwerty/reep/main/data"
FILES = {
    "people": "people.csv",
    "teams": "teams.csv",
    "competitions": "competitions.csv",
    "seasons": "seasons.csv",
    "names": "names.csv",
}


class ReepAdapter(SourceAdapter):
    def cache_path(self, data_dir: Path) -> Path:
        return data_dir / "raw" / "reep"

    def fetch(
        self, leagues: list[str], seasons: list[int], ctx: FetchContext
    ) -> Iterator[CoverageUnit]:
        target_dir = self.cache_path(ctx.data_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        for spec in self.enabled_readers():
            filename = FILES.get(spec.method)
            if filename is None:
                raise InventoryError(
                    f"Quelle reep: unbekannte Reader-Methode '{spec.method}' in "
                    "configs/inventory.yaml. Bekannte Methoden: " + ", ".join(sorted(FILES))
                )
            path = target_dir / filename
            if not path.exists():
                ctx.throttle.wait()
                ctx.budget.spend(1)
                url = f"{BASE_URL}/{filename}"
                log.info("Quelle reep: lade %s nach %s", url, path)
                part = path.with_suffix(path.suffix + ".part")
                with urllib.request.urlopen(url, timeout=120) as resp:
                    part.write_bytes(resp.read())
                part.rename(path)  # atomar: erst .part, dann rename
            else:
                log.info("Quelle reep: %s aus Cache", filename)
            frame = pl.read_csv(path, infer_schema_length=0)
            yield CoverageUnit(spec.method, None, None, frame, spec.fields)
