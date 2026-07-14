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

import gzip
import io
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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


def inventory_league_names() -> dict[str, str]:
    """Wettbewerbs-Code -> Inventur-Liga-Name aus configs/inventory.yaml.

    Quelle ist ``sources.transfermarkt.competition_ids`` (GER-Bundesliga: L1,
    ...), umgedreht auf L1 -> GER-Bundesliga. Genau das Vokabular, unter dem
    die Inventur-Adapter melden — die Coverage-Meldung nutzt es, damit
    meta.coverage_levels die Bundesliga nicht doppelt fuehrt (Code UND Name).
    Eine fehlende oder kaputte Datei liefert ein leeres Mapping (die Meldung
    faellt dann auf den Code zurueck), nie einen Fehler.
    """
    import yaml

    from squadvector_core.config import get_configs_dir

    path = get_configs_dir() / "inventory.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {}
    if not isinstance(data, dict):
        return {}
    tm = ((data.get("sources") or {}).get("transfermarkt") or {})
    competition_ids = tm.get("competition_ids") or {}
    if not isinstance(competition_ids, dict):
        return {}
    return {
        str(code): str(liga)
        for liga, code in competition_ids.items()
        if isinstance(liga, str) and isinstance(code, str)
    }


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


SOFASCORE_SOURCE = "sofascore"
TRANSFERMARKT_SOURCE = "transfermarkt"

# Sofascore-Coverage je Endpunkt (Story 10.1): Reader-Name -> (Cache-Praefix,
# Pflichtfeld der Antwort). Die Reader-Namen sind bewusst ANDERE als die der
# Inventur-Adapter derselben Quelle (sofascore fuehrt read_leagues,
# read_seasons, read_league_table): so bleibt der Report je Reader eindeutig.
# Das LIGA-Vokabular ist dagegen exakt dasselbe wie dort (GER-Bundesliga, nicht
# L1) — meta.coverage_levels gruppiert nach (source, league, season), zwei
# Vokabulare fuehrten die Bundesliga in derselben Quelle doppelt.
SOFASCORE_READERS: dict[str, tuple[str, str]] = {
    "event_statistics": ("statistics", "statistics"),
    "event_graph": ("graph", "graphPoints"),
    "event_incidents": ("incidents", "incidents"),
}

# Transfermarkt-Massendaten aus dem R2-Spiegel (Story 10.1): Reader-Name ->
# (Datei, Kernfelder). Eigener Reader-Namensraum — der TM-Inventur-Adapter
# fuehrt game_events und game_lineups aus dem player-scores-Datensatz bereits
# unter genau diesen Namen; gleiche Namen wuerden dessen Zeilen still
# ueberschreiben statt zu ergaenzen.
TRANSFERMARKT_READERS: dict[str, tuple[str, tuple[str, ...]]] = {
    "r2_game_events": (
        "game_events.csv.gz",
        ("game_event_id", "date", "game_id", "minute", "type", "club_id"),
    ),
    "r2_game_lineups": (
        "game_lineups.csv.gz",
        ("game_lineups_id", "date", "game_id", "player_id", "club_id", "type"),
    ),
}

# Nur echte Endpunkt-Antworten tragen einen Datenstand. ``event_map.json``
# schreibt die Pipeline SELBST am Ende jedes Builds, ``*.leer.json`` ist ein
# 404-Marker: beide wuerden den Stichtag auf die Bauzeit schieben — genau das,
# was die Meldung vermeiden soll (ein Wochen altes Dataset saehe bei jedem
# Build frisch aus).
SOFASCORE_PAYLOAD_PRAEFIXE = (
    "seasons",
    "events",
    "statistics",
    "graph",
    "incidents",
    "lineups",
)

_EVENTS_DATEI = re.compile(r"^events_(\d+)_(\d+)_r(\d+)\.json$")
_SAISON_CODE = re.compile(r"^(\d{2})/(\d{2})$")

# Eine leere JSON-Antwort ("{}") ist zwei Bytes: alles darueber traegt Inhalt.
_MIN_PAYLOAD_BYTES = 3


def _lies_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _ist_payload_datei(name: str) -> bool:
    """Echte Endpunkt-Antwort? (kein event_map.json, kein .leer.json-Marker)"""
    if name.endswith(".leer.json") or not name.endswith(".json"):
        return False
    return name.split("_", 1)[0].split(".", 1)[0] in SOFASCORE_PAYLOAD_PRAEFIXE


def _lies_csv_gz(path: Path) -> pl.DataFrame:
    """gzip-CSV in ein Polars-Frame (nur Lesen, kein Cache-Invalidieren).

    Die Coverage-Meldung liest den TM-Spiegel schreibgeschuetzt; eine kaputte
    Datei degradiert nur die Meldung (der Aufrufer faengt den Fehler und
    ueberspringt die Quelle), sie beruehrt den Bestand nie.
    """
    raw = gzip.decompress(path.read_bytes())
    return pl.read_csv(io.BytesIO(raw), infer_schema_length=10000)


def _hat_inhalt(path: Path) -> bool:
    """Existiert die Cache-Datei und traegt sie Inhalt? (kein Volltext-Parse)

    Gebraucht wird nur "da und nicht leer": ein Volltext-Parse je Event waere
    bei einem gefuellten Fenster fuenfstellig oft JSON im kritischen
    Build-Pfad, fuer eine Antwort, die eine Datei-Statistik schon gibt.
    """
    try:
        return path.stat().st_size >= _MIN_PAYLOAD_BYTES
    except OSError:
        return False


def _saison_aus_year(year: Any) -> int | None:
    """Sofascore-year ('24/25') zurueck aufs TM-Startjahr (2024)."""
    if isinstance(year, bool):
        return None
    if isinstance(year, int):
        return year if 1990 <= year <= 2100 else None
    if not isinstance(year, str):
        return None
    text = year.strip()
    match = _SAISON_CODE.match(text)
    if match:
        return 2000 + int(match.group(1))
    if text.isdigit() and len(text) == 4:
        return int(text)
    return None


def sofascore_coverage_rows(
    data_dir: Path,
    tournaments: dict[str, int],
    league_names: dict[str, str],
    *,
    run_id: str,
    created_at: datetime,
) -> list[dict]:
    """Coverage je Endpunkt, Liga und Saison aus dem Sofascore-Rohbestand.

    Basis ist ausschliesslich der Cache unter ``data/raw/sofascore/``: die
    seasons-Antworten binden Turnier und Saison, die Runden-Antworten liefern
    die event-ids je (Liga, Saison). Fuer jeden Endpunkt zaehlt, wie viele
    dieser Events eine verwertbare Cache-Datei haben — genau die
    Vollstaendigkeit, die der Backfill herstellt.

    Quellseitig leere Antworten (404-Marker) zaehlen NICHT als fehlend: die
    Quelle hat fuer dieses Event strukturell nichts, ein Abruf koennte das nie
    aendern. Solche Events fallen aus dem Nenner, sonst druecken sie die
    fill_rate dauerhaft unter 1. Eine vorhandene, aber inhaltlich leere Datei
    (z. B. leere incidents-Liste) zaehlt als abgedeckt (existiert, hat Inhalt).

    ``league_names`` bildet den Wettbewerbs-Code (L1) auf den Inventur-Liga-
    Namen (GER-Bundesliga) ab: dasselbe Vokabular wie der Sofascore-Inventur-
    Adapter, sonst fuehrt meta.coverage_levels die Bundesliga doppelt.

    Die Meldung ist KEIN Abruf-Lauf: ``created_at`` ist der Datenstand des
    Caches (juengste Mtime), nie die Bauzeit — sonst saehe ein Wochen alter
    Bestand bei jedem Build frisch aus.
    """
    raw = data_dir / "raw" / SOFASCORE_SOURCE
    if not raw.is_dir():
        return []
    code_je_turnier = {int(tid): str(code) for code, tid in tournaments.items()}

    # (turnier_id, season_id) -> TM-Startjahr
    saison_index: dict[tuple[int, int], int] = {}
    for tournament_id, _code in sorted(code_je_turnier.items()):
        payload = _lies_json(raw / f"seasons_{tournament_id}.json")
        if not isinstance(payload, dict):
            continue
        for entry in payload.get("seasons") or []:
            if not isinstance(entry, dict):
                continue
            season_id = entry.get("id")
            saison = _saison_aus_year(entry.get("year"))
            if isinstance(season_id, int) and not isinstance(season_id, bool) and saison:
                saison_index[(tournament_id, season_id)] = saison

    # (Liga, Saison) -> entdeckte event-ids
    events_je_kombi: dict[tuple[str, int], set[int]] = {}
    for path in sorted(raw.glob("events_*.json")):
        match = _EVENTS_DATEI.match(path.name)
        if match is None:
            continue
        tournament_id, season_id = int(match.group(1)), int(match.group(2))
        code = code_je_turnier.get(tournament_id)
        saison = saison_index.get((tournament_id, season_id))
        if code is None or saison is None:
            continue
        payload = _lies_json(path)
        if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
            continue
        for event in payload["events"]:
            if isinstance(event, dict):
                event_id = event.get("id")
                if isinstance(event_id, int) and not isinstance(event_id, bool):
                    events_je_kombi.setdefault((code, saison), set()).add(event_id)

    rows: list[dict] = []
    for (code, saison), event_ids in sorted(events_je_kombi.items()):
        liga = league_names.get(code, code)
        for reader, (praefix, field) in sorted(SOFASCORE_READERS.items()):
            vorhanden = 0
            nenner = 0
            for event_id in sorted(event_ids):
                path = raw / f"{praefix}_{event_id}.json"
                if _hat_inhalt(path):
                    vorhanden += 1
                    nenner += 1
                elif _hat_inhalt(path.with_suffix(".leer.json")):
                    # 404-Marker: quellseitig strukturell leer — nicht in den
                    # Nenner, kein Abruf koennte das je heben.
                    continue
                else:
                    nenner += 1
            rows.append(
                {
                    "run_id": run_id,
                    "source": SOFASCORE_SOURCE,
                    "league": liga,
                    "season": saison,
                    "reader": reader,
                    "field": field,
                    "row_count": nenner,
                    "non_null_count": vorhanden,
                    "fill_rate": (vorhanden / nenner) if nenner else None,
                    "status": "ok",
                    "created_at": created_at,
                }
            )
    return rows


def sofascore_cache_stand(data_dir: Path) -> datetime | None:
    """Datenstand des Sofascore-Rohbestands: juengste Mtime ECHTER Antworten.

    Nur echte Endpunkt-Antworten zaehlen (siehe ``_ist_payload_datei``):
    ``event_map.json`` schreibt die Pipeline SELBST am Ende jedes Builds und
    ``*.leer.json`` ist ein 404-Marker. Beide wuerden den Stichtag auf die
    Bauzeit schieben — genau der Fehler, den diese Meldung vermeidet.
    """
    raw = data_dir / "raw" / SOFASCORE_SOURCE
    if not raw.is_dir():
        return None
    stand: float | None = None
    for path in raw.glob("*.json"):
        if not _ist_payload_datei(path.name):
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        stand = mtime if stand is None else max(stand, mtime)
    if stand is None:
        return None
    return datetime.fromtimestamp(stand, tz=timezone.utc)


def transfermarkt_cache_stand(data_dir: Path) -> datetime | None:
    """Datenstand der TM-Massendaten: juengste Mtime der R2-CSV-Spiegel.

    Analog zu ``sofascore_cache_stand`` der ehrliche Stichtag: der Datenstand
    des Datensatzes, nie die Bauzeit. Der Datenstand steht in der begleitenden
    ``.meta.json`` (Last-Modified), aber die Datei-Mtime reicht als Anker fuer
    den Idempotenz-Guard (ein unveraenderter Datensatz meldet nicht erneut).
    """
    raw = data_dir / "raw" / TRANSFERMARKT_SOURCE
    if not raw.is_dir():
        return None
    stand: float | None = None
    for reader, (datei, _felder) in TRANSFERMARKT_READERS.items():
        path = raw / datei
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        stand = mtime if stand is None else max(stand, mtime)
    if stand is None:
        return None
    return datetime.fromtimestamp(stand, tz=timezone.utc)


def transfermarkt_coverage_rows(
    data_dir: Path,
    league_names: dict[str, str],
    seasons: list[int],
    *,
    run_id: str,
    created_at: datetime,
) -> list[dict]:
    """Coverage der TM-Massendaten je Reader, Liga und Saison (Story 10.1).

    Liest ``game_events`` und ``game_lineups`` aus den R2-CSV-Spiegeln und
    meldet je (Liga, Saison) die Fuellgrade der Kernfelder — analog zum
    Sofascore-Pfad und ueber denselben Inventur-Report. So traegt
    ``meta.sources`` fuer transfermarkt echte ``coverage_rows`` statt 0.

    Eigener Reader-Namensraum (``r2_game_events``/``r2_game_lineups``) und das
    Inventur-Liga-Vokabular (GER-Bundesliga ueber ``league_names``): weder
    Reader-Namen noch Liga-Vokabular kollidieren mit dem TM-Inventur-Adapter,
    der ``game_events``/``game_lineups`` bereits fuehrt.

    ``created_at`` ist der Datenstand des Datensatzes, nie die Bauzeit.
    """
    raw = data_dir / "raw" / TRANSFERMARKT_SOURCE
    games_path = raw / "games.csv.gz"
    if not raw.is_dir() or not games_path.is_file():
        return []
    # league_names: Wettbewerbs-Code (L1) -> Inventur-Liga-Name (GER-Bundesliga).
    if not league_names:
        return []
    try:
        games = _lies_csv_gz(games_path).select(
            ["game_id", "competition_id", "season"]
        )
    except (OSError, pl.exceptions.PolarsError):
        return []
    games = (
        games.with_columns(pl.col("game_id").cast(pl.Int64, strict=False))
        .filter(
            pl.col("competition_id").is_in(list(league_names))
            & pl.col("season").is_in(seasons)
        )
        .drop_nulls("game_id")
    )
    if games.height == 0:
        return []
    zuordnung = {
        int(gid): (league_names[str(comp)], int(saison))
        for gid, comp, saison in games.iter_rows()
    }

    rows: list[dict] = []
    for reader, (datei, felder) in sorted(TRANSFERMARKT_READERS.items()):
        path = raw / datei
        if not path.is_file():
            continue
        try:
            frame = _lies_csv_gz(path)
        except (OSError, pl.exceptions.PolarsError):
            continue
        if "game_id" not in frame.columns:
            continue
        frame = frame.with_columns(pl.col("game_id").cast(pl.Int64, strict=False))
        # game_id -> (Liga, Saison) je Zeile; Zeilen ausserhalb des Fensters
        # (andere Ligen/Saisons) fallen weg.
        je_kombi: dict[tuple[str, int], list[int]] = {}
        for idx, gid in enumerate(frame.get_column("game_id").to_list()):
            kombi = zuordnung.get(gid) if gid is not None else None
            if kombi is not None:
                je_kombi.setdefault(kombi, []).append(idx)
        for (liga, saison), indizes in sorted(je_kombi.items()):
            teil = frame[indizes]
            hoehe = teil.height
            for feld in felder:
                if feld in teil.columns:
                    non_null = int(teil.get_column(feld).count())
                    fill = (non_null / hoehe) if hoehe else None
                    status = "ok"
                else:
                    non_null = 0
                    fill = None
                    status = "fehlt"
                rows.append(
                    {
                        "run_id": run_id,
                        "source": TRANSFERMARKT_SOURCE,
                        "league": liga,
                        "season": saison,
                        "reader": reader,
                        "field": feld,
                        "row_count": hoehe,
                        "non_null_count": non_null,
                        "fill_rate": fill,
                        "status": status,
                        "created_at": created_at,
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

    def latest_coverage_created_at(self, source: str) -> datetime | None:
        """Juengster Coverage-Stichtag einer Quelle (None ohne Zeilen).

        Idempotenz-Guard der Coverage-Meldung: ein Build, der denselben
        Datenstand meldet, schreibt keine zweite identische Runde in die
        append-only Report-DB.
        """
        with self._connect() as con:
            row = con.execute(
                "SELECT max(created_at) FROM coverage WHERE source = ?", [source]
            ).fetchone()
        return row[0] if row else None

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
