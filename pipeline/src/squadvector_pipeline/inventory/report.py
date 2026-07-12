"""Coverage computation (Polars) and the DuckDB report store.

The report is a structured table artifact under ``data/raw/inventory/``
(AD-12: reports are data). Tables: ``runs``, ``coverage``, ``findings``.
Each run appends; nothing is ever deleted. NULL convention: a value outside
the source coverage is NULL, never 0 — ``fill_rate`` is NULL (unknown) when
a frame has no rows AND when the column is missing entirely (status
``fehlt``); 0.0 means "column present, all values NULL".

Schema versioning: DuckDB (1.5.x) kennt kein ``PRAGMA user_version``, der
Marker liegt deshalb in der Tabelle ``schema_version``. Eine neuere Version
als der Code erwartet fuehrt zu einer deutschen Fehlermeldung statt stillem
Spalten-Misalignment; alle INSERTs nennen ihre Spalten explizit.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import polars as pl

from .adapters.base import InventoryError

_SCHEMA_VERSION = 1

_SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS runs (
        run_id VARCHAR NOT NULL,
        source VARCHAR NOT NULL,
        leagues VARCHAR,
        seasons VARCHAR,
        status VARCHAR NOT NULL,
        message VARCHAR,
        requests INTEGER,
        requests_estimated INTEGER,
        requests_file_based INTEGER,
        new_cache_files INTEGER,
        overwritten_cache_files INTEGER,
        duration_s DOUBLE,
        started_at TIMESTAMP,
        finished_at TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS coverage (
        run_id VARCHAR NOT NULL,
        source VARCHAR NOT NULL,
        league VARCHAR,
        season INTEGER,
        reader VARCHAR NOT NULL,
        field VARCHAR NOT NULL,
        row_count BIGINT NOT NULL,
        non_null_count BIGINT NOT NULL,
        fill_rate DOUBLE,
        status VARCHAR NOT NULL,
        created_at TIMESTAMP NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS findings (
        run_id VARCHAR NOT NULL,
        source VARCHAR NOT NULL,
        probe VARCHAR NOT NULL,
        befund VARCHAR NOT NULL,
        detail VARCHAR,
        created_at TIMESTAMP NOT NULL
    )
    """,
    "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)",
]

# Bestehende Datenbanken (Version 0, ohne Marker) werden additiv migriert;
# die Daten-Tabellen bleiben append-only unangetastet.
_MIGRATIONS = [
    "ALTER TABLE runs ADD COLUMN IF NOT EXISTS requests_estimated INTEGER",
    "ALTER TABLE runs ADD COLUMN IF NOT EXISTS requests_file_based INTEGER",
    "ALTER TABLE runs ADD COLUMN IF NOT EXISTS overwritten_cache_files INTEGER",
]


def new_run_id() -> str:
    return uuid.uuid4().hex


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_naive(value: object) -> object:
    """Konvention der Report-DB: alle TIMESTAMP-Spalten sind UTC-naiv.

    DuckDB konvertiert tz-aware Python-Datetimes beim INSERT in naive
    TIMESTAMP-Spalten in die Session-Zeitzone (z. B. Europe/Berlin) — deshalb
    wird jeder Timestamp VOR dem INSERT explizit UTC-naiv gemacht.
    """
    if isinstance(value, datetime) and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def coverage_rows(
    frame: pl.DataFrame,
    fields: list[str] | tuple[str, ...],
    *,
    run_id: str,
    source: str,
    league: str | None,
    season: int | None,
    reader: str,
) -> list[dict]:
    """Computes per-field coverage: row count, non-NULL count, fill rate.

    Fields declared in the config but absent from the frame get status
    ``fehlt`` and fill_rate NULL (0.0 wuerde "Spalte da, alles NULL"
    bedeuten). NaN counts as NULL (enforced at the ingest edge, see
    ``adapters.base.to_polars``).
    """
    rows: list[dict] = []
    height = frame.height
    now = utc_now()
    for field in fields:
        if field in frame.columns:
            non_null = int(frame.get_column(field).count())
            status = "ok"
            fill_rate = (non_null / height) if height > 0 else None
        else:
            non_null = 0
            status = "fehlt"
            fill_rate = None  # fehlende Spalte: Fuellgrad unbekannt, nie 0.0
        rows.append(
            {
                "run_id": run_id,
                "source": source,
                "league": league,
                "season": season,
                "reader": reader,
                "field": field,
                "row_count": height,
                "non_null_count": non_null,
                "fill_rate": fill_rate,
                "status": status,
                "created_at": now,
            }
        )
    return rows


class ReportStore:
    """Single writer for ``data/raw/inventory/inventory.duckdb``."""

    def __init__(self, data_dir: Path) -> None:
        self.db_path = data_dir / "raw" / "inventory" / "inventory.duckdb"

    def _connect(self) -> duckdb.DuckDBPyConnection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            con = duckdb.connect(str(self.db_path))
        except duckdb.Error as exc:
            raise InventoryError(
                f"Report-Datenbank {self.db_path} laesst sich nicht oeffnen "
                f"(gesperrt oder beschaedigt): {exc}"
            ) from exc
        try:
            for stmt in _SCHEMA:
                con.execute(stmt)
            row = con.execute("SELECT max(version) FROM schema_version").fetchone()
            version = row[0] if row else None
            if version is not None and version > _SCHEMA_VERSION:
                raise InventoryError(
                    f"Report-Datenbank {self.db_path} hat Schema-Version {version}, "
                    f"dieser Code erwartet {_SCHEMA_VERSION}. Bitte die passende "
                    "Pipeline-Version verwenden, sonst drohen falsch zugeordnete Spalten."
                )
            for stmt in _MIGRATIONS:
                con.execute(stmt)
            if version is None or version < _SCHEMA_VERSION:
                con.execute("DELETE FROM schema_version")
                con.execute(
                    "INSERT INTO schema_version (version) VALUES (?)", [_SCHEMA_VERSION]
                )
        except duckdb.Error as exc:
            con.close()
            raise InventoryError(
                f"Report-Datenbank {self.db_path}: Schema-Abgleich fehlgeschlagen: {exc}"
            ) from exc
        except InventoryError:
            con.close()
            raise
        return con

    def record_run(self, run: dict) -> None:
        with self._connect() as con:
            con.execute(
                """
                INSERT INTO runs (
                    run_id, source, leagues, seasons, status, message,
                    requests, requests_estimated, requests_file_based,
                    new_cache_files, overwritten_cache_files,
                    duration_s, started_at, finished_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    run["run_id"],
                    run["source"],
                    run.get("leagues"),
                    run.get("seasons"),
                    run["status"],
                    run.get("message"),
                    run.get("requests"),
                    run.get("requests_estimated"),
                    run.get("requests_file_based"),
                    run.get("new_cache_files"),
                    run.get("overwritten_cache_files"),
                    run.get("duration_s"),
                    # UTC-naiv vor dem INSERT (siehe _utc_naive)
                    _utc_naive(run.get("started_at")),
                    _utc_naive(run.get("finished_at")),
                ],
            )

    def record_coverage(self, rows: list[dict]) -> None:
        if not rows:
            return
        with self._connect() as con:
            con.executemany(
                """
                INSERT INTO coverage (
                    run_id, source, league, season, reader, field,
                    row_count, non_null_count, fill_rate, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    [
                        r["run_id"],
                        r["source"],
                        r["league"],
                        r["season"],
                        r["reader"],
                        r["field"],
                        r["row_count"],
                        r["non_null_count"],
                        r["fill_rate"],
                        r["status"],
                        # UTC-naiv vor dem INSERT (siehe _utc_naive)
                        _utc_naive(r["created_at"]),
                    ]
                    for r in rows
                ],
            )

    def record_finding(
        self, *, run_id: str, source: str, probe: str, befund: str, detail: str | None = None
    ) -> None:
        with self._connect() as con:
            con.execute(
                "INSERT INTO findings (run_id, source, probe, befund, detail, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                # UTC-naiv vor dem INSERT (siehe _utc_naive)
                [run_id, source, probe, befund, detail, _utc_naive(utc_now())],
            )

    def exists(self) -> bool:
        return self.db_path.exists()

    def latest_coverage(self) -> pl.DataFrame:
        """Latest coverage row per (source, league, season, reader, field)."""
        with self._connect() as con:
            return con.sql(
                """
                SELECT source, league, season, reader, field,
                       row_count, non_null_count, fill_rate, status
                FROM (
                    SELECT *, row_number() OVER (
                        PARTITION BY source, coalesce(league, ''),
                                     coalesce(season, -1), reader, field
                        ORDER BY created_at DESC, run_id DESC
                    ) AS rn
                    FROM coverage
                )
                WHERE rn = 1
                ORDER BY source, league NULLS FIRST, season NULLS FIRST, reader, field
                """
            ).pl()

    def findings(self) -> pl.DataFrame:
        with self._connect() as con:
            return con.sql(
                "SELECT created_at, source, probe, befund, detail "
                "FROM findings ORDER BY created_at"
            ).pl()

    def latest_findings(self) -> pl.DataFrame:
        """Only the newest finding per (source, probe); history stays in the DB."""
        with self._connect() as con:
            return con.sql(
                """
                SELECT created_at, source, probe, befund, detail
                FROM (
                    SELECT *, row_number() OVER (
                        PARTITION BY source, probe
                        ORDER BY created_at DESC, run_id DESC
                    ) AS rn
                    FROM findings
                )
                WHERE rn = 1
                ORDER BY created_at
                """
            ).pl()

    def runs(self) -> pl.DataFrame:
        with self._connect() as con:
            return con.sql(
                "SELECT started_at, source, status, requests, new_cache_files, "
                "overwritten_cache_files, duration_s, message FROM runs ORDER BY started_at"
            ).pl()
