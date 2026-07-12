"""Ingest fuer das ID-Mapping (AR-4, AR-5): TM-Register, reep-Spiegel, ESPN.

Downloads sind cache-first und atomar (.part -> rename, Muster aus den
Inventur-Probes): jede Datei kostet hoechstens 1 Request (R2 fuer
Transfermarkt, GitHub Raw fuer reep), ein Wiederholungslauf laedt nichts
neu. Die Dateien liegen versioniert unter ``data/raw/`` (Primaerbestand)
mit Meta-Datei (URL, Last-Modified, Ladezeitpunkt, Groesse) — der Build
referenziert diesen eingefrorenen Quell-Stand im Manifest (AD-2).

ESPN kommt ohne Netz aus dem vorhandenen soccerdata-Cache
(``data/raw/data/ESPN/Schedule_*.json``).
"""

from __future__ import annotations

import gzip
import io
import json
import logging
import re
import urllib.request
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

import duckdb
import polars as pl

from ..snapshot import SnapshotError

log = logging.getLogger("squadvector.mapping")

# Technische Konstanten (Infrastruktur-Routen aus der Inventur-Verprobung),
# keine fachlichen Parameter: der fachliche Register-Scope (Wettbewerbe,
# Mindest-Saison) kommt aus configs/domain.yaml (mapping.register, AR-13).
R2_BASE = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
REEP_BASE = "https://raw.githubusercontent.com/withqwerty/reep/main/data"

TM_FILES = ("players", "clubs", "games")
REEP_FILES = ("people", "teams")


@dataclass
class RawFileInfo:
    """Eingefrorener Quell-Stand einer Roh-Datei fuers Manifest (AD-2)."""

    quelle: str
    datei: str
    pfad: str
    groesse_bytes: int
    stand: str | None  # Last-Modified des Servers, wenn bekannt
    geladen: str | None  # UTC-Zeitpunkt des Downloads (None = Cache-Treffer)
    requests: int

    def as_dict(self) -> dict:
        return {
            "quelle": self.quelle,
            "datei": self.datei,
            "groesse_bytes": self.groesse_bytes,
            "stand": self.stand,
            "geladen": self.geladen,
            "requests": self.requests,
        }


@dataclass
class IngestResult:
    """Alle Frames des Mapping-Laufs plus Roh-Datei-Staende."""

    players: pl.DataFrame
    clubs: pl.DataFrame
    games: pl.DataFrame
    reep_players: pl.DataFrame
    reep_teams: pl.DataFrame
    espn_teams: pl.DataFrame
    espn_games: pl.DataFrame
    raw_files: list[RawFileInfo] = field(default_factory=list)
    # Duplikat-Zaehler je Register-Tabelle (unique keep='first' im Load):
    # Transparenz-Ausweis fuers Manifest, das DQ-Gate bleibt der Schutz.
    duplicates: dict[str, int] = field(default_factory=dict)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _meta_path(target: Path) -> Path:
    return target.parent / (target.name + ".meta.json")


def _download(url: str, target: Path, quelle: str) -> RawFileInfo:
    """Atomarer Download (.part -> rename) mit Meta-Datei, genau 1 Request."""
    target.parent.mkdir(parents=True, exist_ok=True)
    log.info("Mapping-Ingest: GET %s", url)
    request = urllib.request.Request(url, headers={"User-Agent": "SquadVector-Pipeline"})
    try:
        with urllib.request.urlopen(request, timeout=300) as resp:
            payload = resp.read()
            last_modified = resp.headers.get("Last-Modified")
    except OSError as exc:
        raise SnapshotError(
            f"Mapping-Ingest: Download {url} fehlgeschlagen ({exc}). Ohne "
            f"{quelle}-Bestand ist kein Mapping-Build moeglich. Der Erst-Lauf "
            "braucht Netz; liegt die Datei schon unter data/raw/, laeuft der "
            "Build ohne Netz aus dem Cache."
        ) from exc
    part = target.with_suffix(target.suffix + ".part")
    part.write_bytes(payload)
    part.rename(target)
    geladen = _utc_now_iso()
    _meta_path(target).write_text(
        json.dumps(
            {
                "url": url,
                "last_modified": last_modified,
                "geladen": geladen,
                "groesse_bytes": len(payload),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    log.info(
        "Mapping-Ingest: %s geladen (%d Bytes, Last-Modified %s)",
        target.name,
        len(payload),
        last_modified or "unbekannt",
    )
    return RawFileInfo(
        quelle=quelle,
        datei=target.name,
        pfad=str(target),
        groesse_bytes=len(payload),
        stand=last_modified,
        geladen=geladen,
        requests=1,
    )


# Oeffentliche Namen des Download-Musters fuer Nutzer ausserhalb dieses
# Moduls (der Register-Refresh nutzt dasselbe atomare .part->rename plus
# Meta-Datei): keine _privaten Importe ueber Modulgrenzen.
download_raw_file = _download
raw_meta_path = _meta_path


def _cached_info(target: Path, quelle: str) -> RawFileInfo:
    stand = None
    geladen = None
    meta_path = _meta_path(target)
    if meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            stand = meta.get("last_modified")
            geladen = meta.get("geladen")
        except (OSError, json.JSONDecodeError):
            pass  # Meta ist reiner Ausweis, ihr Fehlen blockiert nichts
    log.info("Mapping-Ingest: %s aus Cache (0 Requests)", target.name)
    return RawFileInfo(
        quelle=quelle,
        datei=target.name,
        pfad=str(target),
        groesse_bytes=target.stat().st_size,
        stand=stand,
        geladen=geladen,
        requests=0,
    )


def fetch_transfermarkt(data_dir: Path) -> tuple[dict[str, Path], list[RawFileInfo]]:
    """players/clubs/games.csv.gz von der verprobten R2-Route, cache-first.

    games.csv.gz uebernimmt die Probe-Kopie (Story 1.3), wenn sie schon
    lokal liegt — derselbe eingefrorene Stand, 0 zusaetzliche Requests.
    """
    base = data_dir / "raw" / "transfermarkt"
    paths: dict[str, Path] = {}
    infos: list[RawFileInfo] = []
    for name in TM_FILES:
        target = base / f"{name}.csv.gz"
        if target.exists():
            infos.append(_cached_info(target, "transfermarkt"))
        elif name == "games" and (base / "probe" / "games.csv.gz").exists():
            probe = base / "probe" / "games.csv.gz"
            part = target.with_suffix(target.suffix + ".part")
            target.parent.mkdir(parents=True, exist_ok=True)
            part.write_bytes(probe.read_bytes())
            part.rename(target)
            probe_meta = probe.parent / "games.csv.gz.meta.json"
            if probe_meta.exists():
                _meta_path(target).write_text(
                    probe_meta.read_text(encoding="utf-8"), encoding="utf-8"
                )
            log.info(
                "Mapping-Ingest: games.csv.gz aus der Probe-Kopie uebernommen "
                "(0 Requests)"
            )
            infos.append(_cached_info(target, "transfermarkt"))
        else:
            infos.append(_download(f"{R2_BASE}/{name}.csv.gz", target, "transfermarkt"))
        paths[name] = target
    return paths, infos


def fetch_reep(data_dir: Path) -> tuple[dict[str, Path], list[RawFileInfo]]:
    """people/teams.csv via GitHub Raw in den versionierten Spiegel data/raw/reep/."""
    base = data_dir / "raw" / "reep"
    paths: dict[str, Path] = {}
    infos: list[RawFileInfo] = []
    for name in REEP_FILES:
        target = base / f"{name}.csv"
        if target.exists():
            infos.append(_cached_info(target, "reep"))
        else:
            infos.append(_download(f"{REEP_BASE}/{name}.csv", target, "reep"))
        paths[name] = target
    return paths, infos


def _invalidate_cache(path: Path) -> None:
    """Kaputte Spiegel-Datei samt Meta entfernen: der naechste Lauf laedt frisch."""
    path.unlink(missing_ok=True)
    _meta_path(path).unlink(missing_ok=True)


_CACHE_HINT = "Die Cache-Datei wurde entfernt: erneut bauen laedt frisch."


def _read_csv_gz(path: Path) -> pl.DataFrame:
    try:
        raw = gzip.decompress(path.read_bytes())
    except (OSError, gzip.BadGzipFile, EOFError, zlib.error) as exc:
        _invalidate_cache(path)
        raise SnapshotError(
            f"Mapping-Ingest: {path} ist nicht lesbar oder korrupt: {exc}. "
            f"{_CACHE_HINT}"
        ) from exc
    try:
        return pl.read_csv(
            io.BytesIO(raw), infer_schema_length=10000, try_parse_dates=True
        )
    except pl.exceptions.PolarsError as exc:
        _invalidate_cache(path)
        raise SnapshotError(
            f"Mapping-Ingest: {path} laesst sich nicht parsen: {exc}. {_CACHE_HINT}"
        ) from exc


def _require_columns(frame: pl.DataFrame, columns: list[str], origin: str) -> None:
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise SnapshotError(
            f"Mapping-Ingest: {origin} ohne erwartete Spalte(n) "
            f"{', '.join(missing)}. Quell-Schema pruefen (docs/daten-katalog.md)."
        )


def _ensure_date(frame: pl.DataFrame, column: str) -> pl.DataFrame:
    """Datums-Guard wie in den Probes: String-Spalte tolerant nach Date."""
    if column in frame.columns and frame.schema[column] != pl.Date:
        frame = frame.with_columns(
            pl.col(column).cast(pl.Utf8).str.to_date(format="%Y-%m-%d", strict=False)
        )
    return frame


def _empty_register_error(origin: str) -> SnapshotError:
    return SnapshotError(
        f"Mapping-Ingest: {origin} liefert nach dem Register-Filter 0 Zeilen. "
        "Quell-Schema und mapping.register-Scope pruefen (docs/daten-katalog.md)."
    )


def _dedupe(
    frame: pl.DataFrame,
    key: str,
    table: str,
    duplicates: dict[str, int] | None,
) -> pl.DataFrame:
    """unique(keep='first') mit Transparenz: Duplikat-Zaehler je Tabelle."""
    deduped = frame.unique(subset=[key], keep="first", maintain_order=True)
    dropped = frame.height - deduped.height
    if dropped:
        log.warning(
            "Mapping-Ingest: %d Duplikat(e) nach %s in %s verworfen (keep first).",
            dropped,
            key,
            table,
        )
    if duplicates is not None:
        duplicates[table] = dropped
    return deduped


def load_tm_players(
    path: Path,
    competitions: list[str],
    min_season: int,
    duplicates: dict[str, int] | None = None,
) -> pl.DataFrame:
    frame = _read_csv_gz(path)
    _require_columns(
        frame,
        ["player_id", "name", "current_club_domestic_competition_id", "last_season"],
        path.name,
    )
    optional = {
        "first_name": pl.Utf8,
        "last_name": pl.Utf8,
        "date_of_birth": pl.Date,
        "position": pl.Utf8,
        "sub_position": pl.Utf8,
        "current_club_id": pl.Int64,
        "current_club_name": pl.Utf8,
        "country_of_citizenship": pl.Utf8,
        "market_value_in_eur": pl.Float64,
        "player_code": pl.Utf8,
    }
    for column, dtype in optional.items():
        if column not in frame.columns:
            frame = frame.with_columns(pl.lit(None, dtype=dtype).alias(column))
    frame = _ensure_date(frame, "date_of_birth")
    # Typ-Drift-Guard: Filter-Spalten tolerant casten, bevor verglichen wird.
    frame = frame.with_columns(
        pl.col("current_club_domestic_competition_id").cast(pl.Utf8, strict=False),
        pl.col("last_season").cast(pl.Int64, strict=False),
    )
    filtered = frame.filter(
        pl.col("current_club_domestic_competition_id").is_in(competitions)
        & (pl.col("last_season") >= min_season)
    ).select(
        pl.col("player_id").cast(pl.Int64),
        pl.col("name").cast(pl.Utf8),
        pl.col("first_name").cast(pl.Utf8),
        pl.col("last_name").cast(pl.Utf8),
        pl.col("date_of_birth").cast(pl.Date),
        pl.col("position").cast(pl.Utf8),
        pl.col("sub_position").cast(pl.Utf8),
        pl.col("current_club_id").cast(pl.Int64),
        pl.col("current_club_name").cast(pl.Utf8),
        pl.col("current_club_domestic_competition_id")
        .cast(pl.Utf8)
        .alias("competition_id"),
        pl.col("country_of_citizenship").cast(pl.Utf8),
        pl.col("market_value_in_eur").cast(pl.Float64),
        pl.col("last_season").cast(pl.Int64),
        pl.col("player_code").cast(pl.Utf8),
    )
    if not filtered.height:
        raise _empty_register_error(path.name)
    return _dedupe(filtered, "player_id", "player", duplicates)


def load_tm_clubs(
    path: Path,
    competitions: list[str],
    duplicates: dict[str, int] | None = None,
) -> pl.DataFrame:
    frame = _read_csv_gz(path)
    _require_columns(frame, ["club_id", "name", "domestic_competition_id"], path.name)
    optional = {"club_code": pl.Utf8, "stadium_name": pl.Utf8, "last_season": pl.Int64}
    for column, dtype in optional.items():
        if column not in frame.columns:
            frame = frame.with_columns(pl.lit(None, dtype=dtype).alias(column))
    frame = frame.with_columns(
        pl.col("domestic_competition_id").cast(pl.Utf8, strict=False),
        pl.col("last_season").cast(pl.Int64, strict=False),
    )
    filtered = frame.filter(
        pl.col("domestic_competition_id").is_in(competitions)
    ).select(
        pl.col("club_id").cast(pl.Int64),
        pl.col("name").cast(pl.Utf8),
        pl.col("club_code").cast(pl.Utf8),
        pl.col("domestic_competition_id").cast(pl.Utf8).alias("competition_id"),
        pl.col("stadium_name").cast(pl.Utf8),
        pl.col("last_season").cast(pl.Int64),
    )
    if not filtered.height:
        raise _empty_register_error(path.name)
    return _dedupe(filtered, "club_id", "club", duplicates)


def load_tm_games(
    path: Path,
    competitions: list[str],
    min_season: int,
    duplicates: dict[str, int] | None = None,
) -> pl.DataFrame:
    frame = _read_csv_gz(path)
    _require_columns(
        frame,
        ["game_id", "competition_id", "season", "date", "home_club_id", "away_club_id"],
        path.name,
    )
    optional = {
        "round": pl.Utf8,
        "home_club_name": pl.Utf8,
        "away_club_name": pl.Utf8,
        "competition_type": pl.Utf8,
    }
    for column, dtype in optional.items():
        if column not in frame.columns:
            frame = frame.with_columns(pl.lit(None, dtype=dtype).alias(column))
    frame = _ensure_date(frame, "date")
    frame = frame.with_columns(
        pl.col("competition_id").cast(pl.Utf8, strict=False),
        pl.col("season").cast(pl.Int64, strict=False),
    )
    filtered = frame.filter(
        pl.col("competition_id").is_in(competitions)
        & (pl.col("season") >= min_season)
    ).select(
        pl.col("game_id").cast(pl.Int64),
        pl.col("competition_id").cast(pl.Utf8),
        pl.col("season").cast(pl.Int64),
        pl.col("round").cast(pl.Utf8),
        pl.col("date").cast(pl.Date),
        pl.col("home_club_id").cast(pl.Int64),
        pl.col("away_club_id").cast(pl.Int64),
        pl.col("home_club_name").cast(pl.Utf8),
        pl.col("away_club_name").cast(pl.Utf8),
        pl.col("competition_type").cast(pl.Utf8),
    )
    if not filtered.height:
        raise _empty_register_error(path.name)
    return _dedupe(filtered, "game_id", "game", duplicates)


def _read_reep_csv(path: Path, columns: list[str]) -> pl.DataFrame:
    """Katalog-Regel: alles als String laden (dtype=str), leere Felder NULL."""
    try:
        frame = pl.read_csv(path, infer_schema_length=0)
    except (OSError, pl.exceptions.PolarsError) as exc:
        _invalidate_cache(path)
        raise SnapshotError(
            f"Mapping-Ingest: {path} ist nicht lesbar: {exc}. {_CACHE_HINT}"
        ) from exc
    _require_columns(frame, columns, path.name)
    frame = frame.select([pl.col(c).cast(pl.Utf8) for c in columns])
    # NULL-Guard: Zeilen ohne reep_id koennen nie Map-Eintraege werden.
    return frame.filter(
        pl.col("reep_id").is_not_null() & (pl.col("reep_id").str.strip_chars() != "")
    )


def load_reep_players(path: Path) -> pl.DataFrame:
    """people.csv, gefiltert auf type == 'player' (Katalog: vor Spieler-Joins).

    Der type-Filter ist case-insensitiv ('Player' zaehlt), NULL faellt raus.
    """
    frame = _read_reep_csv(
        path, ["reep_id", "type", "name", "date_of_birth", "key_transfermarkt", "key_espn"]
    )
    return frame.filter(
        pl.col("type").str.strip_chars().str.to_lowercase() == "player"
    )


def load_reep_teams(path: Path) -> pl.DataFrame:
    return _read_reep_csv(
        path,
        ["reep_id", "name", "country", "stadium", "key_transfermarkt", "key_espn"],
    )


_ESPN_FILE_PATTERN = re.compile(r"^Schedule_(?P<league>.+)_(?P<datum>\d{8})\.json$")

# Tolerantes Datums-Parsen: ESPN liefert je nach Endpoint-Variante Minuten-
# oder Sekunden-Genauigkeit, teils mit Offset statt 'Z'.
_ESPN_DATE_FORMATS = ("%Y-%m-%dT%H:%MZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d")


def _parse_espn_date(raw: Any):
    text = str(raw or "").strip()
    if not text:
        return None
    for fmt in _ESPN_DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def load_espn_cache(data_dir: Path) -> tuple[pl.DataFrame, pl.DataFrame]:
    """ESPN-Teams und -Spiele aus dem soccerdata-Cache, ohne Netz.

    Ein fehlender Cache ist kein Fehler: ESPN ist die zweite gemappte
    Quelle, ohne Bestand bleiben die Frames leer und der Report weist 0 aus.
    """
    cache_dir = data_dir / "raw" / "data" / "ESPN"
    teams: dict[str, dict] = {}
    games: dict[str, dict] = {}
    if cache_dir.is_dir():
        for path in sorted(cache_dir.iterdir()):
            match = _ESPN_FILE_PATTERN.match(path.name)
            if match is None:
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise SnapshotError(
                    f"Mapping-Ingest: ESPN-Cache-Datei {path} ist nicht lesbar: {exc}"
                ) from exc
            league = match.group("league")
            # Defensiv gegen Struktur-Drift: unerwartete Typen in der
            # Event-Struktur sind ein Befund mit Dateipfad, kein Traceback.
            try:
                events = data.get("events", []) if isinstance(data, dict) else None
                if events is None:
                    raise TypeError("Wurzel ist kein JSON-Objekt")
                for event in events:
                    if not isinstance(event, dict):
                        raise TypeError("Event ist kein JSON-Objekt")
                    event_id = str(event.get("id", "")).strip()
                    competitions = event.get("competitions") or [{}]
                    competitors = competitions[0].get("competitors") or []
                    sides: dict[str, dict] = {}
                    for competitor in competitors:
                        team = competitor.get("team") or {}
                        team_id = str(team.get("id", "")).strip()
                        name = team.get("name") or team.get("displayName") or ""
                        if team_id:
                            teams.setdefault(
                                team_id, {"source_entity_id": team_id, "name": name}
                            )
                        sides[competitor.get("homeAway", "")] = {
                            "id": team_id or None,
                            "name": name or None,
                        }
                    event_date = _parse_espn_date(event.get("date"))
                    if event_date is None:
                        log.info(
                            "Mapping-Ingest: ESPN-Spiel %s ohne parsebares "
                            "Datum (%r) — bleibt ohne Spiel-Index-Join.",
                            event_id or "?",
                            event.get("date"),
                        )
                    if not event_id or event_id in games:
                        continue
                    home = sides.get("home", {})
                    away = sides.get("away", {})
                    games[event_id] = {
                        "source_entity_id": event_id,
                        "league": league,
                        "date": event_date,
                        "home_source_entity_id": home.get("id"),
                        "away_source_entity_id": away.get("id"),
                        "home_name": home.get("name"),
                        "away_name": away.get("name"),
                    }
            except (AttributeError, TypeError, IndexError, KeyError) as exc:
                raise SnapshotError(
                    f"Mapping-Ingest: ESPN-Cache-Datei {path} hat eine "
                    f"unerwartete Struktur: {exc}"
                ) from exc
    teams_schema = {"source_entity_id": pl.Utf8, "name": pl.Utf8}
    games_schema = {
        "source_entity_id": pl.Utf8,
        "league": pl.Utf8,
        "date": pl.Date,
        "home_source_entity_id": pl.Utf8,
        "away_source_entity_id": pl.Utf8,
        "home_name": pl.Utf8,
        "away_name": pl.Utf8,
    }
    teams_frame = pl.DataFrame(
        sorted(teams.values(), key=lambda t: t["source_entity_id"]), schema=teams_schema
    )
    games_frame = pl.DataFrame(
        sorted(games.values(), key=lambda g: g["source_entity_id"]), schema=games_schema
    )
    log.info(
        "Mapping-Ingest: ESPN-Cache liefert %d Teams und %d Spiele",
        teams_frame.height,
        games_frame.height,
    )
    return teams_frame, games_frame


def run_ingest(data_dir: Path, mapping_config: Mapping[str, Any]) -> IngestResult:
    """Gesamter Ingest: Downloads (cache-first), Laden, Filtern.

    Der Register-Scope (Wettbewerbe, Mindest-Saison) kommt aus der
    validierten mapping-Sektion von configs/domain.yaml (AR-13).
    """
    register = mapping_config["register"]
    competitions = [str(c) for c in register["competitions"]]
    min_season = int(register["min_season"])
    duplicates: dict[str, int] = {}
    tm_paths, tm_infos = fetch_transfermarkt(data_dir)
    reep_paths, reep_infos = fetch_reep(data_dir)
    espn_teams, espn_games = load_espn_cache(data_dir)
    result = IngestResult(
        players=load_tm_players(tm_paths["players"], competitions, min_season, duplicates),
        clubs=load_tm_clubs(tm_paths["clubs"], competitions, duplicates),
        games=load_tm_games(tm_paths["games"], competitions, min_season, duplicates),
        reep_players=load_reep_players(reep_paths["people"]),
        reep_teams=load_reep_teams(reep_paths["teams"]),
        espn_teams=espn_teams,
        espn_games=espn_games,
        raw_files=[*tm_infos, *reep_infos],
        duplicates=duplicates,
    )
    log.info(
        "Mapping-Ingest: Register %d Spieler, %d Vereine, %d Spiele; "
        "reep %d Spieler-Zeilen, %d Team-Zeilen",
        result.players.height,
        result.clubs.height,
        result.games.height,
        result.reep_players.height,
        result.reep_teams.height,
    )
    return result


def write_register_tables(con: duckdb.DuckDBPyConnection, result: IngestResult) -> None:
    """core-Register (kanonische TM-IDs) plus stats-Herkunftstabellen.

    Die stats-Tabellen tragen je Zeile ihre Herkunft (source) — Konvention
    fuer alle spaeteren stats-Ingests.
    """
    con.register("df_players", result.players.to_arrow())
    con.execute("CREATE TABLE core.player AS SELECT * FROM df_players")
    con.register("df_clubs", result.clubs.to_arrow())
    con.execute("CREATE TABLE core.club AS SELECT * FROM df_clubs")
    con.register("df_games", result.games.to_arrow())
    con.execute("CREATE TABLE core.game AS SELECT * FROM df_games")

    espn_teams = result.espn_teams.with_columns(pl.lit("espn").alias("source")).select(
        ["source", "source_entity_id", "name"]
    )
    con.register("df_source_teams", espn_teams.to_arrow())
    con.execute("CREATE TABLE stats.source_team AS SELECT * FROM df_source_teams")
    espn_games = result.espn_games.with_columns(pl.lit("espn").alias("source")).select(
        [
            "source",
            "source_entity_id",
            "league",
            "date",
            "home_source_entity_id",
            "away_source_entity_id",
            "home_name",
            "away_name",
        ]
    )
    con.register("df_source_games", espn_games.to_arrow())
    con.execute("CREATE TABLE stats.source_game AS SELECT * FROM df_source_games")
