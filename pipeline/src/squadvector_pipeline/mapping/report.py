"""Mapping-Report und Pruef-Queue (FR-46, AR-16) als Snapshot-Tabellen.

Je Quellenpaar entstehen Zaehlzeilen (Match-Rate, Anteile) und eine
Auto-Match-Stichprobe: mindestens ``audit_sample_size`` zufaellige
Auto-Matches (deterministischer Seed aus der snapshot_id), bei weniger
alle. Review-Faelle und Stichproben-Faelle landen als Queue-Eintraege in
``meta.mapping_queue`` — mit deutschen Feld-Vergleichen (Quellenwerte
nebeneinander, "weicht ab", nicht abgedeckt) direkt aus dem Build, damit
die API nur noch das Overlay mit dem Nutzer-Store rechnet.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from typing import Any

import duckdb
import polars as pl

from squadvector_core.text import normalize_name

from .engine import (
    STATUS_AUTO,
    STATUS_MANUAL,
    STATUS_REVIEW,
    STATUS_UNMATCHED,
    MapEntry,
    MappingEntries,
)
from .ingest import IngestResult

CASE_REVIEW = "review"
CASE_AUDIT_SAMPLE = "audit_sample"

# Fuer dieses Paar gilt die Register-Semantik der Match-Rate (siehe
# build_outputs): Anteil der Register-Eintraege mit reep-Bruecke.
REEP_PAIR = "reep-transfermarkt"

ENTITY_LABELS = {"player": "Spieler", "club": "Verein", "game": "Spiel"}


@dataclass
class QueueCase:
    """Ein Eintrag der Pruef-Queue (meta.mapping_queue)."""

    case_id: str
    case_type: str  # review | audit_sample
    source_pair: str
    source: str
    entity_type: str
    source_entity_id: str
    source_label: str
    candidate_id: int | None
    candidate_label: str | None
    score: float | None
    method: str | None
    fields: list[dict[str, Any]]


@dataclass
class MappingOutputs:
    report_rows: list[dict[str, Any]]
    sample_rows: list[dict[str, Any]]
    queue_cases: list[QueueCase]

    def manifest_summary(self) -> dict[str, Any]:
        pairs: dict[str, Any] = {}
        for row in self.report_rows:
            pairs.setdefault(row["source_pair"], {})[row["entity_type"]] = {
                key: row[key] for key in ("total", "auto", "review", "manual", "unmatched")
            }
        queue_counts = {
            CASE_REVIEW: sum(1 for c in self.queue_cases if c.case_type == CASE_REVIEW),
            CASE_AUDIT_SAMPLE: sum(
                1 for c in self.queue_cases if c.case_type == CASE_AUDIT_SAMPLE
            ),
        }
        return {
            "pairs": pairs,
            "queue": queue_counts,
            "samples": [
                {k: row[k] for k in ("source_pair", "sample_size", "auto_total")}
                for row in self.sample_rows
            ],
        }


def _pair(source: str) -> str:
    return f"{source}-transfermarkt"


def _field(
    label: str, source: str, source_value: Any, candidate_value: Any
) -> dict[str, Any]:
    """Ein Feld-Vergleich: Quellenwerte nebeneinander (UX-DR20).

    ``abgedeckt`` False heisst: diese Quelle traegt fuer das Feld keinen
    Wert (gestricheltes Tag im Frontend). "weicht ab" nur, wenn beide
    Seiten einen Wert tragen und er normalisiert differiert.
    """
    source_text = None if source_value is None else str(source_value).strip() or None
    candidate_text = (
        None if candidate_value is None else str(candidate_value).strip() or None
    )
    weicht_ab = (
        source_text is not None
        and candidate_text is not None
        and normalize_name(source_text) != normalize_name(candidate_text)
    )
    return {
        "label": label,
        "werte": [
            {"quelle": source, "wert": source_text, "abgedeckt": source_text is not None},
            {
                "quelle": "transfermarkt",
                "wert": candidate_text,
                "abgedeckt": candidate_text is not None,
            },
        ],
        "weicht_ab": weicht_ab,
    }


class _ValueLookup:
    """Anzeige-Werte je Entitaet fuer die Queue, aus den Ingest-Frames."""

    def __init__(self, ingest: IngestResult) -> None:
        self.register_players = self._index(ingest.players, "player_id")
        self.register_clubs = self._index(ingest.clubs, "club_id")
        self.register_games = self._index(ingest.games, "game_id")
        self.reep_players = self._index(ingest.reep_players, "reep_id")
        self.reep_teams = self._index(ingest.reep_teams, "reep_id")
        self.espn_teams = self._index(ingest.espn_teams, "source_entity_id")
        self.espn_games = self._index(ingest.espn_games, "source_entity_id")

    @staticmethod
    def _index(frame: pl.DataFrame, key: str) -> dict[str, dict[str, Any]]:
        if not frame.height:
            return {}
        return {str(row[key]): row for row in frame.iter_rows(named=True)}

    def source_row(self, entry: MapEntry) -> dict[str, Any]:
        if entry.source == "reep":
            table = self.reep_players if entry.entity_type == "player" else self.reep_teams
        elif entry.entity_type == "club":
            table = self.espn_teams
        else:
            table = self.espn_games
        return table.get(entry.source_entity_id, {})

    def canonical_row(self, entity_type: str, canonical_id: int | None) -> dict[str, Any]:
        if canonical_id is None:
            return {}
        table = {
            "player": self.register_players,
            "club": self.register_clubs,
            "game": self.register_games,
        }[entity_type]
        return table.get(str(canonical_id), {})

    def fields(self, entry: MapEntry, canonical_id: int | None) -> list[dict[str, Any]]:
        source_row = self.source_row(entry)
        canonical_row = self.canonical_row(entry.entity_type, canonical_id)
        if entry.entity_type == "player":
            return [
                _field("Name", entry.source, source_row.get("name"), canonical_row.get("name")),
                _field(
                    "Geburtsdatum",
                    entry.source,
                    source_row.get("date_of_birth"),
                    canonical_row.get("date_of_birth"),
                ),
                # reep traegt keinen Vereins-Kontext: gestricheltes Tag.
                _field(
                    "Verein",
                    entry.source,
                    source_row.get("club_name"),
                    canonical_row.get("current_club_name"),
                ),
            ]
        if entry.entity_type == "club":
            return [
                _field("Name", entry.source, source_row.get("name"), canonical_row.get("name")),
                _field(
                    "Stadion",
                    entry.source,
                    source_row.get("stadium"),
                    canonical_row.get("stadium_name"),
                ),
            ]
        return [
            _field("Datum", entry.source, source_row.get("date"), canonical_row.get("date")),
            _field(
                "Heim",
                entry.source,
                source_row.get("home_name"),
                canonical_row.get("home_club_name"),
            ),
            _field(
                "Auswärts",
                entry.source,
                source_row.get("away_name"),
                canonical_row.get("away_club_name"),
            ),
        ]

    def source_label(self, entry: MapEntry) -> str:
        row = self.source_row(entry)
        if entry.entity_type == "game":
            teile = [str(row.get("date") or "?"), f"{row.get('home_name') or '?'} – {row.get('away_name') or '?'}"]
            return " ".join(teile)
        return str(row.get("name") or entry.source_entity_id)

    def canonical_label(self, entity_type: str, canonical_id: int | None) -> str | None:
        if canonical_id is None:
            return None
        row = self.canonical_row(entity_type, canonical_id)
        if not row:
            return str(canonical_id)
        if entity_type == "game":
            return (
                f"{row.get('date') or '?'} "
                f"{row.get('home_club_name') or '?'} – {row.get('away_club_name') or '?'}"
            )
        return str(row.get("name") or canonical_id)


def _queue_case(entry: MapEntry, case_type: str, lookup: _ValueLookup) -> QueueCase:
    candidate_id = entry.candidate_id if case_type == CASE_REVIEW else entry.canonical_id
    return QueueCase(
        case_id=f"{case_type}:{entry.source}:{entry.entity_type}:{entry.source_entity_id}",
        case_type=case_type,
        source_pair=_pair(entry.source),
        source=entry.source,
        entity_type=entry.entity_type,
        source_entity_id=entry.source_entity_id,
        source_label=lookup.source_label(entry),
        candidate_id=candidate_id,
        candidate_label=lookup.canonical_label(entry.entity_type, candidate_id),
        score=entry.score,
        method=entry.method,
        fields=lookup.fields(entry, candidate_id),
    )


def _sample_seed(snapshot_id: str) -> int:
    """Deterministischer Seed aus der snapshot_id (AR-16, reproduzierbar)."""
    return int.from_bytes(hashlib.sha256(snapshot_id.encode("utf-8")).digest()[:8], "big")


def build_outputs(
    entries: MappingEntries,
    ingest: IngestResult,
    *,
    snapshot_id: str,
    cutoff_utc: str,
    sample_size: int,
) -> MappingOutputs:
    """Report-Zeilen, Stichproben und Queue-Faelle eines Mapping-Laufs."""
    lookup = _ValueLookup(ingest)
    register_totals = {
        "player": ingest.players.height,
        "club": ingest.clubs.height,
        "game": ingest.games.height,
    }
    by_pair: dict[str, list[MapEntry]] = {}
    for entry in entries.all:
        by_pair.setdefault(_pair(entry.source), []).append(entry)

    report_rows: list[dict[str, Any]] = []
    sample_rows: list[dict[str, Any]] = []
    queue_cases: list[QueueCase] = []
    rng = random.Random(_sample_seed(snapshot_id))

    for pair in sorted(by_pair):
        pair_entries = by_pair[pair]
        for entity_type in ("player", "club", "game"):
            typed = [e for e in pair_entries if e.entity_type == entity_type]
            if not typed:
                continue
            counts = {
                status: sum(1 for e in typed if e.status == status)
                for status in (STATUS_AUTO, STATUS_REVIEW, STATUS_MANUAL, STATUS_UNMATCHED)
            }
            if pair == REEP_PAIR:
                # reep erzeugt nur Brueckenzeilen, source-seitig waere die
                # Rate konstruktionsbedingt 1,0. Kennzahl ist deshalb der
                # Anteil der REGISTER-Eintraege mit reep-Bruecke: total und
                # unmatched zaehlen gegen das Register (ohne je Eintrag
                # eine unmatched-Zeile zu erzeugen).
                register_total = register_totals.get(entity_type, 0)
                bridged = len(
                    {
                        e.canonical_id
                        for e in typed
                        if e.canonical_id is not None
                        and e.status in (STATUS_AUTO, STATUS_MANUAL)
                    }
                )
                total = register_total
                unmatched = max(register_total - bridged, 0)
                rate = (bridged / register_total) if register_total else None
            else:
                total = len(typed)
                matched = counts[STATUS_AUTO] + sum(
                    1
                    for e in typed
                    if e.status == STATUS_MANUAL and e.canonical_id is not None
                )
                unmatched = counts[STATUS_UNMATCHED]
                rate = (matched / total) if total else None
            report_rows.append(
                {
                    "source_pair": pair,
                    "entity_type": entity_type,
                    "total": total,
                    "auto": counts[STATUS_AUTO],
                    "review": counts[STATUS_REVIEW],
                    "manual": counts[STATUS_MANUAL],
                    "unmatched": unmatched,
                    "match_rate": rate,
                }
            )

        # Review-Faelle des Paars in die Queue.
        for entry in pair_entries:
            if entry.status == STATUS_REVIEW:
                queue_cases.append(_queue_case(entry, CASE_REVIEW, lookup))

        # Auto-Match-Stichprobe je Quellenpaar: >= sample_size oder alle.
        # Pool deterministisch sortiert, damit der Seed reproduzierbar zieht.
        pool = sorted(
            (e for e in pair_entries if e.status == STATUS_AUTO),
            key=lambda e: (e.entity_type, e.source_entity_id),
        )
        drawn = rng.sample(pool, min(sample_size, len(pool))) if pool else []
        for entry in sorted(drawn, key=lambda e: (e.entity_type, e.source_entity_id)):
            queue_cases.append(_queue_case(entry, CASE_AUDIT_SAMPLE, lookup))
        sample_rows.append(
            {
                "source_pair": pair,
                "sample_size": len(drawn),
                "planned_size": sample_size,
                "auto_total": len(pool),
                "drawn_at_utc": cutoff_utc,
            }
        )

    return MappingOutputs(
        report_rows=report_rows, sample_rows=sample_rows, queue_cases=queue_cases
    )


def append_source_map_rows(
    con: duckdb.DuckDBPyConnection, entity_type: str, rows: list[list[Any]]
) -> int:
    """Anhang-Vertrag fuer core.source_map_<entity_type>: INSERT ohne CREATE.

    Die Tabelle entsteht genau EINMAL, in ``write_mapping_tables`` (die
    Mapping-Phase laeuft vor den Snapshot-Phasen). Spaetere Quellen — die
    Sofascore-Zuordnung aus Story 10.1 — haengen ihre Zeilen nur an. Eine
    zweite CREATE-Runde wuerde die espn-Zeilen ueberschreiben.

    Der Zeilentyp ist der bestehende: (source, source_entity_id, canonical_id,
    status, method, score). Der kritische DQ-Duplikat-Check schluesselt auf
    (source, source_entity_id) — jede Quell-ID darf hier nur einmal
    auftauchen, dafuer sorgt der Aufrufer (siehe snapshot/zuordnung.py,
    Eindeutigkeits-Vertrag).
    """
    if not rows:
        return 0
    table = f"core.source_map_{entity_type}"
    con.executemany(f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?, ?)", rows)
    return len(rows)


def write_mapping_tables(
    con: duckdb.DuckDBPyConnection, entries: MappingEntries, outputs: MappingOutputs
) -> None:
    """source_map-Tabellen (core) plus Report/Stichprobe/Queue (meta).

    Einziger CREATE-Ort der source_map-Tabellen: spaetere Quellen haengen
    ueber ``append_source_map_rows`` an, sie legen nie neu an.
    """
    for entity_type, typed in (
        ("player", entries.players),
        ("club", entries.clubs),
        ("game", entries.games),
    ):
        table = f"core.source_map_{entity_type}"
        con.execute(
            f"CREATE TABLE {table} ("
            "source VARCHAR NOT NULL, source_entity_id VARCHAR NOT NULL, "
            "canonical_id BIGINT, status VARCHAR NOT NULL, method VARCHAR, "
            "score DOUBLE)"
        )
        if typed:
            con.executemany(
                f"INSERT INTO {table} VALUES (?, ?, ?, ?, ?, ?)",
                [
                    [e.source, e.source_entity_id, e.canonical_id, e.status, e.method, e.score]
                    for e in typed
                ],
            )

    con.execute(
        "CREATE TABLE meta.mapping_report ("
        "source_pair VARCHAR NOT NULL, entity_type VARCHAR NOT NULL, "
        "total BIGINT NOT NULL, auto BIGINT NOT NULL, review BIGINT NOT NULL, "
        "manual BIGINT NOT NULL, unmatched BIGINT NOT NULL, match_rate DOUBLE)"
    )
    if outputs.report_rows:
        con.executemany(
            "INSERT INTO meta.mapping_report VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                [
                    r["source_pair"],
                    r["entity_type"],
                    r["total"],
                    r["auto"],
                    r["review"],
                    r["manual"],
                    r["unmatched"],
                    r["match_rate"],
                ]
                for r in outputs.report_rows
            ],
        )

    con.execute(
        "CREATE TABLE meta.mapping_sample ("
        "source_pair VARCHAR NOT NULL, sample_size BIGINT NOT NULL, "
        "planned_size BIGINT NOT NULL, auto_total BIGINT NOT NULL, "
        "drawn_at_utc VARCHAR NOT NULL)"
    )
    if outputs.sample_rows:
        con.executemany(
            "INSERT INTO meta.mapping_sample VALUES (?, ?, ?, ?, ?)",
            [
                [
                    r["source_pair"],
                    r["sample_size"],
                    r["planned_size"],
                    r["auto_total"],
                    r["drawn_at_utc"],
                ]
                for r in outputs.sample_rows
            ],
        )

    con.execute(
        "CREATE TABLE meta.mapping_queue ("
        "case_id VARCHAR NOT NULL, case_type VARCHAR NOT NULL, "
        "source_pair VARCHAR NOT NULL, source VARCHAR NOT NULL, "
        "entity_type VARCHAR NOT NULL, source_entity_id VARCHAR NOT NULL, "
        "source_label VARCHAR NOT NULL, candidate_id BIGINT, "
        "candidate_label VARCHAR, score DOUBLE, method VARCHAR, "
        "fields_json VARCHAR NOT NULL)"
    )
    if outputs.queue_cases:
        con.executemany(
            "INSERT INTO meta.mapping_queue VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                [
                    c.case_id,
                    c.case_type,
                    c.source_pair,
                    c.source,
                    c.entity_type,
                    c.source_entity_id,
                    c.source_label,
                    c.candidate_id,
                    c.candidate_label,
                    c.score,
                    c.method,
                    json.dumps(c.fields, ensure_ascii=False),
                ]
                for c in outputs.queue_cases
            ],
        )
