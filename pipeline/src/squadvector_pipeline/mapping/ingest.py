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
from typing import Any, Mapping, Sequence

import duckdb
import polars as pl

from squadvector_core.game_status import (
    STATUS_LIVE,
    derive_game_status,
    is_espn_end_status,
    is_espn_special_status,
    parse_display_clock,
)

from ..brand import PIPELINE_USER_AGENT
from ..snapshot import SnapshotError

log = logging.getLogger("squadvector.mapping")

# Technische Konstanten (Infrastruktur-Routen aus der Inventur-Verprobung),
# keine fachlichen Parameter: der fachliche Register-Scope (Wettbewerbe,
# Mindest-Saison) kommt aus configs/domain.yaml (mapping.register, AR-13).
R2_BASE = "https://pub-e682421888d945d684bcae8890b0ec20.r2.dev/data"
REEP_BASE = "https://raw.githubusercontent.com/withqwerty/reep/main/data"

TM_FILES = ("players", "clubs", "games", "competitions")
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
    competitions: pl.DataFrame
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
    request = urllib.request.Request(url, headers={"User-Agent": PIPELINE_USER_AGENT})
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
# Meta-Datei, der Events-Schritt aus Story 2.4 zusaetzlich das
# CSV-GZ-Lesen): keine _privaten Importe ueber Modulgrenzen.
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


# Oeffentlicher Name (siehe Alias-Block oben): der Events-Schritt liest
# game_events.csv.gz mit demselben Guard (Cache-Invalidierung bei Korruption).
read_csv_gz = _read_csv_gz


def _require_columns(frame: pl.DataFrame, columns: list[str], origin: str) -> None:
    missing = [c for c in columns if c not in frame.columns]
    if missing:
        raise SnapshotError(
            f"Mapping-Ingest: {origin} ohne erwartete Spalte(n) "
            f"{', '.join(missing)}. Quell-Schema pruefen (docs/daten-katalog.md)."
        )


def _ensure_date(frame: pl.DataFrame, column: str) -> pl.DataFrame:
    """Datums-Guard: die Spalte tolerant nach Date, je nach Eingangstyp.

    ``_read_csv_gz`` liest mit ``try_parse_dates=True``. Ein reines Datum
    ("1987-06-24") wird dann bereits als ``pl.Date`` erkannt und faellt hier
    durch. Wo die Inferenz aber einen Zeitanteil sieht, entsteht ein
    ``pl.Datetime`` — der frueher ueber ``cast(Utf8)`` zu
    "1987-06-24 00:00:00.000000" wurde und ``str.to_date(%Y-%m-%d)`` daraus
    NULL machte (0 von 7.989 Geburtsdaten gefuellt). Ein Datetime wird deshalb
    DIREKT auf Date gecastet (Zeitanteil faellt sauber weg), nur der echte
    String-/Freitext-Fall geht ueber den toleranten ``str.to_date``-Pfad.
    """
    if column not in frame.columns:
        return frame
    dtype = frame.schema[column]
    if dtype == pl.Date:
        return frame
    if isinstance(dtype, pl.Datetime):
        return frame.with_columns(pl.col(column).cast(pl.Date))
    return frame.with_columns(
        pl.col(column).cast(pl.Utf8).str.to_date(format="%Y-%m-%d", strict=False)
    )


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
        # Soft-Facts (Story 10.2): Koerpergroesse und starker Fuss, jeder Wert
        # ausserhalb der Quell-Coverage bleibt NULL (unbekannt, nie 0/leer).
        "height_in_cm": pl.Int64,
        "foot": pl.Utf8,
    }
    for column, dtype in optional.items():
        if column not in frame.columns:
            frame = frame.with_columns(pl.lit(None, dtype=dtype).alias(column))
    frame = _ensure_date(frame, "date_of_birth")
    # Rueckennummer (Story 2.5): das players-Register traegt keine Nummern —
    # die Spalte startet NULL, die Lineups-Phase fuellt die juengste
    # bekannte Nummer je Spieler aus game_lineups nach.
    frame = frame.with_columns(pl.lit(None, dtype=pl.Int64).alias("rueckennummer"))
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
        pl.col("rueckennummer").cast(pl.Int64),
        pl.col("height_in_cm").cast(pl.Int64, strict=False),
        pl.col("foot").cast(pl.Utf8),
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
        # Historische Endstaende (Story 2.1): leere Zellen bleiben NULL
        # (unbekannt), nie 0.
        "home_club_goals": pl.Int64,
        "away_club_goals": pl.Int64,
        # Formationen (Story 2.5, Katalog Z. 3639f): Freitext wie "4-2-3-1"
        # oder "4-3-3 Attacking"; leere Zellen bleiben NULL.
        "home_club_formation": pl.Utf8,
        "away_club_formation": pl.Utf8,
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
        pl.col("home_club_goals").cast(pl.Int64, strict=False).alias("home_goals"),
        pl.col("away_club_goals").cast(pl.Int64, strict=False).alias("away_goals"),
        pl.col("home_club_formation").cast(pl.Utf8).alias("home_formation"),
        pl.col("away_club_formation").cast(pl.Utf8).alias("away_formation"),
    )
    if not filtered.height:
        raise _empty_register_error(path.name)
    return _dedupe(filtered, "game_id", "game", duplicates)


def _display_name(slug: Any) -> str | None:
    """Anzeige-Name aus dem TM-Namens-Slug ("premier-league" -> "Premier League").

    Die Quelle traegt nur Slugs (Katalog, Issue #355): die De-Slug-Regel ist
    eine reine Anzeige-Transformation beim Ingest, keine Kuratierung.
    """
    text = str(slug or "").strip()
    if not text:
        return None
    return " ".join(part.capitalize() for part in text.split("-"))


def load_tm_competitions(
    path: Path,
    competitions: list[str],
    display_order: Sequence[str] = (),
    display_names: Mapping[str, str] | None = None,
    duplicates: dict[str, int] | None = None,
) -> pl.DataFrame:
    """core.competition: kuratierte Codes des Register-Scopes (AR-13).

    ``sort_order`` kommt aus configs/domain.yaml (competitions.display_order):
    konfigurierte Codes bekommen ihren Listen-Index, alles andere NULL —
    Unkonfiguriertes sortiert die API alphabetisch dahinter.
    ``display_names`` (competitions.display_names) uebersteuert die
    De-Slug-Anzeige dort, wo sie sichtbar falsch ist ("laliga" -> "Laliga").
    """
    frame = _read_csv_gz(path)
    _require_columns(frame, ["competition_id", "name"], path.name)
    if "country_name" not in frame.columns:
        frame = frame.with_columns(pl.lit(None, dtype=pl.Utf8).alias("country_name"))
    frame = frame.with_columns(pl.col("competition_id").cast(pl.Utf8, strict=False))
    filtered = frame.filter(pl.col("competition_id").is_in(competitions))
    if not filtered.height:
        raise _empty_register_error(path.name)
    order = {str(code): index for index, code in enumerate(display_order)}
    names = dict(display_names or {})
    rows = [
        {
            "code": str(row["competition_id"]),
            "name": names.get(str(row["competition_id"]))
            or _display_name(row["name"])
            or str(row["competition_id"]),
            "country": _non_empty_text(row.get("country_name")),
            "sort_order": order.get(str(row["competition_id"])),
        }
        for row in filtered.iter_rows(named=True)
    ]
    result = pl.DataFrame(
        rows,
        schema={
            "code": pl.Utf8,
            "name": pl.Utf8,
            "country": pl.Utf8,
            "sort_order": pl.Int64,
        },
    )
    return _dedupe(result, "code", "competition", duplicates)


def _non_empty_text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _read_reep_csv(
    path: Path, columns: list[str], optional: Sequence[str] = ()
) -> pl.DataFrame:
    """Katalog-Regel: alles als String laden (dtype=str), leere Felder NULL.

    ``optional`` sind Spalten, die die Quelle tragen KANN, aber nicht muss
    (z. B. ``key_sofascore``, das aeltere reep-Spiegel nicht fuehren): fehlt
    eine, wird sie als NULL-Spalte ergaenzt statt den Ingest zu brechen.
    """
    try:
        frame = pl.read_csv(path, infer_schema_length=0)
    except (OSError, pl.exceptions.PolarsError) as exc:
        _invalidate_cache(path)
        raise SnapshotError(
            f"Mapping-Ingest: {path} ist nicht lesbar: {exc}. {_CACHE_HINT}"
        ) from exc
    _require_columns(frame, columns, path.name)
    for column in optional:
        if column not in frame.columns:
            frame = frame.with_columns(pl.lit(None, dtype=pl.Utf8).alias(column))
    frame = frame.select([pl.col(c).cast(pl.Utf8) for c in [*columns, *optional]])
    # NULL-Guard: Zeilen ohne reep_id koennen nie Map-Eintraege werden.
    return frame.filter(
        pl.col("reep_id").is_not_null() & (pl.col("reep_id").str.strip_chars() != "")
    )


def load_reep_players(path: Path) -> pl.DataFrame:
    """people.csv, gefiltert auf type == 'player' (Katalog: vor Spieler-Joins).

    Der type-Filter ist case-insensitiv ('Player' zaehlt), NULL faellt raus.
    ``key_sofascore`` (Story 10.2) ist die deterministische Bruecke der
    Sofascore-Spieler-ID auf das kanonische Register und wird optional
    mitgelesen: fehlt sie, bleibt sie NULL und die Bruecke faellt auf den
    Trikotnummern-Join zurueck.
    """
    frame = _read_reep_csv(
        path,
        ["reep_id", "type", "name", "date_of_birth", "key_transfermarkt", "key_espn"],
        optional=["key_sofascore"],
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


def _parse_espn_kickoff(raw: Any) -> datetime | None:
    """Anstosszeit als naive UTC-Zeit — nur bei echtem Zeitanteil.

    Reine Datums-Varianten ("2024-08-24") liefern None: eine unbekannte
    Anstosszeit wird nie zu 00:00 (NULL heisst unbekannt).
    """
    text = str(raw or "").strip()
    if not text or "T" not in text:
        return None
    for fmt in ("%Y-%m-%dT%H:%MZ", "%Y-%m-%dT%H:%M:%SZ"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _parse_score(raw: Any) -> int | None:
    """ESPN-Score ("2", 2, "2.0") tolerant nach int; alles andere NULL.

    Plausibilitaets-Schranke 0..999: Unfug-Werte ("1e300") wuerden sonst
    erst beim Polars-Frame-Bau als Int64-Ueberlauf platzen.
    """
    if isinstance(raw, bool):
        return None
    text = str(raw).strip() if raw is not None else ""
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not number.is_integer() or not 0 <= number <= 999:
        return None
    return int(number)


def _parse_period(raw: Any) -> int | None:
    """ESPN-Periode (1, "2", 2.0) tolerant nach int, analog _parse_score.

    bool ist in Python int-Subklasse und wird explizit verworfen, Perioden
    ausserhalb 1..9 sind Unfug und werden NULL.
    """
    if isinstance(raw, bool):
        return None
    text = str(raw).strip() if raw is not None else ""
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    if not number.is_integer() or not 1 <= number <= 9:
        return None
    return int(number)


# Rangfolge der ESPN-Status-States fuer Duplikate ueber mehrere
# Schedule-Dateien: der fortgeschrittenste Stand gewinnt (post > in > pre),
# bei Gleichstand die spaeter gelesene Datei (sorted() = juengster Spieltag).
_ESPN_STATE_RANK = {"pre": 0, "in": 1, "post": 2}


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
                            "score": _parse_score(competitor.get("score")),
                        }
                    event_date = _parse_espn_date(event.get("date"))
                    if event_date is None:
                        log.info(
                            "Mapping-Ingest: ESPN-Spiel %s ohne parsebares "
                            "Datum (%r) — bleibt ohne Spiel-Index-Join.",
                            event_id or "?",
                            event.get("date"),
                        )
                    if not event_id:
                        continue
                    home = sides.get("home", {})
                    away = sides.get("away", {})
                    # Quell-Status fuer die datenstand-first Ableitung
                    # (Story 2.1): status.type traegt Name/State/completed,
                    # displayClock und period die Spielminute.
                    status = event.get("status") or {}
                    if not isinstance(status, dict):
                        raise TypeError("Event-Status ist kein JSON-Objekt")
                    status_type = status.get("type") or {}
                    if not isinstance(status_type, dict):
                        raise TypeError("Event-Status-Typ ist kein JSON-Objekt")
                    completed = status_type.get("completed")
                    record = {
                        "source_entity_id": event_id,
                        "league": league,
                        "date": event_date,
                        "home_source_entity_id": home.get("id"),
                        "away_source_entity_id": away.get("id"),
                        "home_name": home.get("name"),
                        "away_name": away.get("name"),
                        "kickoff_utc": _parse_espn_kickoff(event.get("date")),
                        "status_name": _non_empty_text(status_type.get("name")),
                        "status_state": _non_empty_text(status_type.get("state")),
                        # bool ist verlangt: Strings wie "false" waeren truthy
                        # und wuerden ein Spiel faelschlich beendet melden.
                        "status_completed": (
                            completed if isinstance(completed, bool) else None
                        ),
                        "display_clock": _non_empty_text(status.get("displayClock")),
                        "period": _parse_period(status.get("period")),
                        "home_score": home.get("score"),
                        "away_score": away.get("score"),
                    }
                    # Dasselbe Event kann in mehreren Schedule-Dateien
                    # auftauchen (Verlegung, Nachholspiel): Status, Score und
                    # Clock sind mutabel, der fortgeschrittenste Stand
                    # gewinnt, nie der zuerst gelesene.
                    existing = games.get(event_id)
                    if existing is not None:
                        old_rank = _ESPN_STATE_RANK.get(
                            existing.get("status_state") or "", -1
                        )
                        new_rank = _ESPN_STATE_RANK.get(
                            record["status_state"] or "", -1
                        )
                        if new_rank < old_rank:
                            continue
                    games[event_id] = record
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
        "kickoff_utc": pl.Datetime(time_unit="us"),
        "status_name": pl.Utf8,
        "status_state": pl.Utf8,
        "status_completed": pl.Boolean,
        "display_clock": pl.Utf8,
        "period": pl.Int64,
        "home_score": pl.Int64,
        "away_score": pl.Int64,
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


def run_ingest(
    data_dir: Path,
    mapping_config: Mapping[str, Any],
    display_order: Sequence[str] = (),
    display_names: Mapping[str, str] | None = None,
) -> IngestResult:
    """Gesamter Ingest: Downloads (cache-first), Laden, Filtern.

    Der Register-Scope (Wettbewerbe, Mindest-Saison) kommt aus der
    validierten mapping-Sektion von configs/domain.yaml (AR-13),
    ``display_order``/``display_names`` aus der competitions-Sektion
    (Anzeige-Sortierung und Namens-Overrides).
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
        competitions=load_tm_competitions(
            tm_paths["competitions"],
            competitions,
            display_order,
            display_names=display_names,
            duplicates=duplicates,
        ),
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


def enrich_games(
    games: pl.DataFrame,
    espn_games: pl.DataFrame,
    espn_game_ids: Mapping[int, str],
) -> pl.DataFrame:
    """core.game um Kickoff, Endstand, Status und Minuten-Tupel erweitern.

    Datenstand-first (AR-8, Logik aus squadvector_core.game_status): Basis
    fuer alle Spiele sind die historischen TM-Endstaende (beide Tore
    vorhanden = beendet, sonst anstehend); kickoff_utc bleibt ohne
    ESPN-Bestand NULL, nie 00:00. Kanonisch gemappte ESPN-Spiele
    (``espn_game_ids``: game_id -> ESPN-Event-ID) bekommen Anstosszeit,
    Live-/Sonderstatus, Minuten-Tupel und — nur bei regulaerem Spielende
    oder laufendem Spiel — den ESPN-Spielstand (Scheduled-Scores der Quelle
    sind Platzhalter-Nullen und werden nie ingestiert).
    """
    espn_rows: dict[str, dict[str, Any]] = (
        {
            str(row["source_entity_id"]): row
            for row in espn_games.iter_rows(named=True)
        }
        if espn_games.height
        else {}
    )
    kickoffs: list[datetime | None] = []
    statuses: list[str] = []
    home_goals_col: list[int | None] = []
    away_goals_col: list[int | None] = []
    periods: list[int | None] = []
    minutes: list[int | None] = []
    addeds: list[int | None] = []
    for row in games.iter_rows(named=True):
        home_goals = row.get("home_goals")
        away_goals = row.get("away_goals")
        endstand = home_goals is not None and away_goals is not None
        kickoff: datetime | None = None
        sonderstatus = False
        in_spiel = False
        period: int | None = None
        minute: int | None = None
        added: int | None = None
        espn_score: tuple[int | None, int | None] = (None, None)
        score_vorhanden = False
        espn_id = espn_game_ids.get(row["game_id"])
        espn = espn_rows.get(espn_id) if espn_id is not None else None
        if espn is not None:
            kickoff = espn.get("kickoff_utc")
            name = espn.get("status_name")
            sonderstatus = is_espn_special_status(name)
            regulaer_beendet = is_espn_end_status(name, espn.get("status_completed"))
            in_spiel = espn.get("status_state") == "in" and not regulaer_beendet
            espn_score = (espn.get("home_score"), espn.get("away_score"))
            score_vorhanden = espn_score[0] is not None and espn_score[1] is not None
            if regulaer_beendet and score_vorhanden:
                endstand = True
                if home_goals is None or away_goals is None:
                    home_goals, away_goals = espn_score
        status = derive_game_status(
            endstand=endstand, in_spiel_daten=in_spiel, sonderstatus=sonderstatus
        )
        if status == STATUS_LIVE and espn is not None:
            # Laufendes Spiel: aktueller Spielstand plus Minuten-Tupel
            # (Periode aus status.period, Minute/Zusatz aus displayClock).
            if score_vorhanden:
                home_goals, away_goals = espn_score
            raw_period = espn.get("period")
            period = raw_period if raw_period is not None and raw_period > 0 else None
            minute, added = parse_display_clock(espn.get("display_clock"))
        kickoffs.append(kickoff)
        statuses.append(status)
        home_goals_col.append(home_goals)
        away_goals_col.append(away_goals)
        periods.append(period)
        minutes.append(minute)
        addeds.append(added)
    return games.with_columns(
        pl.Series("home_goals", home_goals_col, dtype=pl.Int64),
        pl.Series("away_goals", away_goals_col, dtype=pl.Int64),
        pl.Series("kickoff_utc", kickoffs, dtype=pl.Datetime(time_unit="us")),
        pl.Series("status", statuses, dtype=pl.Utf8),
        pl.Series("minute_period", periods, dtype=pl.Int64),
        pl.Series("minute", minutes, dtype=pl.Int64),
        pl.Series("minute_added", addeds, dtype=pl.Int64),
    )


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
    con.register("df_competitions", result.competitions.to_arrow())
    con.execute("CREATE TABLE core.competition AS SELECT * FROM df_competitions")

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
