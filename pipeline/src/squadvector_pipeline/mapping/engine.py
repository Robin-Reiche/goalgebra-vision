"""Mapping-Engine (FR-46, AR-5, AR-13): Store > reep > Fuzzy, Status-Enum.

Erzeugt je Quell-Entitaet genau einen Map-Eintrag mit Status
``auto``/``review``/``manual``/``unmatched``. Fuzzy (rapidfuzz) ist der
konservative Fallback: Score-Mix aus Namens-Aehnlichkeit, Geburtsdatum
(hart: Mismatch disqualifiziert, fehlend = neutral) und Vereins-Kontext
(Bonus); Schwellen und Gewichte kommen ausschliesslich aus
``configs/domain.yaml`` (kein Hardcoding). Spiele joinen ueber den
Spiel-Index Datum + gemappte Teams (Katalog-Join-Strategie, kein Fuzzy).

Nutzer-Entscheidungen aus dem Store ueberstimmen alles: bestaetigt/manuell
wird Status ``manual`` mit der entschiedenen kanonischen ID, abgelehnt wird
Status ``unmatched`` (haengt an keiner Entitaet) mit Methode ``user``.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Mapping

import polars as pl
from rapidfuzz import fuzz

from squadvector_core.text import normalize_name
from squadvector_core.userstore import (
    ACTION_ABGELEHNT,
    ACTION_BESTAETIGT,
    DecisionKey,
    MappingDecision,
)

from ..snapshot import SnapshotError

log = logging.getLogger("squadvector.mapping")

STATUS_AUTO = "auto"
STATUS_REVIEW = "review"
STATUS_MANUAL = "manual"
STATUS_UNMATCHED = "unmatched"
STATUSES = (STATUS_AUTO, STATUS_REVIEW, STATUS_MANUAL, STATUS_UNMATCHED)

METHOD_USER = "user"
METHOD_REEP = "reep"
METHOD_FUZZY = "fuzzy"
METHOD_GAME_INDEX = "game_index"

SOURCE_TRANSFERMARKT = "transfermarkt"
SOURCE_REEP = "reep"
SOURCE_ESPN = "espn"
SOURCE_SOFASCORE = "sofascore"


@dataclass
class MapEntry:
    """Eine Zeile der source_map-Tabellen plus Review-Kandidat fuer die Queue."""

    source: str
    entity_type: str  # player | club | game
    source_entity_id: str
    canonical_id: int | None
    status: str
    method: str | None
    score: float | None = None
    # Nur fuer status=review: der vorgeschlagene Kandidat der Pruef-Queue.
    candidate_id: int | None = None

    @property
    def key(self) -> DecisionKey:
        return (self.source, self.source_entity_id, self.entity_type)


def _fail(message: str) -> SnapshotError:
    return SnapshotError(f"configs/domain.yaml: {message}")


def validate_mapping_config(domain: dict[str, Any]) -> dict[str, Any]:
    """Validiert die mapping-Sektion (AR-13), analog zur dq-Validierung."""
    mapping = domain.get("mapping")
    if not isinstance(mapping, dict):
        raise _fail("Abschnitt 'mapping' fehlt oder ist kein Mapping.")
    unknown = sorted(
        str(k) for k in mapping if k not in ("fuzzy", "audit_sample_size", "register")
    )
    if unknown:
        raise _fail(
            f"mapping.{unknown[0]} ist unbekannt. "
            "Erlaubt: fuzzy, audit_sample_size, register."
        )
    fuzzy = mapping.get("fuzzy")
    if not isinstance(fuzzy, dict):
        raise _fail("mapping.fuzzy fehlt oder ist kein Mapping.")
    unknown = sorted(
        str(k) for k in fuzzy if k not in ("auto", "review", "margin", "weights")
    )
    if unknown:
        raise _fail(
            f"mapping.fuzzy.{unknown[0]} ist unbekannt. "
            "Erlaubt: auto, review, margin, weights."
        )
    for key in ("auto", "review", "margin"):
        value = fuzzy.get(key)
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not 0 <= value <= 1
        ):
            raise _fail(f"mapping.fuzzy.{key} muss eine Zahl zwischen 0 und 1 sein.")
    if fuzzy["review"] > fuzzy["auto"]:
        raise _fail("mapping.fuzzy.review darf nicht ueber mapping.fuzzy.auto liegen.")
    weights = fuzzy.get("weights")
    if not isinstance(weights, dict):
        raise _fail("mapping.fuzzy.weights fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in weights if k not in ("name", "birthdate", "club"))
    if unknown:
        raise _fail(
            f"mapping.fuzzy.weights.{unknown[0]} ist unbekannt. "
            "Erlaubt: name, birthdate, club."
        )
    for key in ("name", "birthdate", "club"):
        value = weights.get(key)
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
            or value < 0
        ):
            raise _fail(f"mapping.fuzzy.weights.{key} muss eine Zahl >= 0 sein.")
    if weights["name"] <= 0:
        raise _fail("mapping.fuzzy.weights.name muss groesser 0 sein (Namens-Anker).")
    sample = mapping.get("audit_sample_size")
    if not isinstance(sample, int) or isinstance(sample, bool) or sample < 1:
        raise _fail("mapping.audit_sample_size muss eine Ganzzahl >= 1 sein.")
    # Register-Scope (fachlich justierbar, AR-13): Wettbewerbe und
    # Mindest-Saison des kanonischen Registers.
    register = mapping.get("register")
    if not isinstance(register, dict):
        raise _fail("mapping.register fehlt oder ist kein Mapping.")
    unknown = sorted(str(k) for k in register if k not in ("competitions", "min_season"))
    if unknown:
        raise _fail(
            f"mapping.register.{unknown[0]} ist unbekannt. "
            "Erlaubt: competitions, min_season."
        )
    competitions = register.get("competitions")
    if (
        not isinstance(competitions, list)
        or not competitions
        or not all(isinstance(c, str) and c.strip() for c in competitions)
    ):
        raise _fail(
            "mapping.register.competitions muss eine nicht-leere Liste "
            "von Wettbewerbs-Codes sein."
        )
    min_season = register.get("min_season")
    if (
        not isinstance(min_season, int)
        or isinstance(min_season, bool)
        or not 1900 <= min_season <= 2100
    ):
        raise _fail(
            "mapping.register.min_season muss eine Jahreszahl zwischen "
            "1900 und 2100 sein."
        )
    return mapping


@dataclass(frozen=True)
class FuzzyCandidate:
    """Kanonische Entitaet als Fuzzy-Kandidat (Register-Seite)."""

    canonical_id: int
    name: str
    birth_date: str | None = None  # ISO YYYY-MM-DD
    club_id: int | None = None  # kanonischer Vereins-Kontext


@dataclass(frozen=True)
class FuzzyRecord:
    """Quell-Entitaet, die per Fuzzy gegen das Register laeuft."""

    source_entity_id: str
    name: str
    birth_date: str | None = None
    club_canonical_id: int | None = None


# Bekannter Platzhalter fuer "Geburtsdatum unbekannt" in Quell-Daten: wird
# wie fehlend behandelt, nie als hartes Disqualifikations-Kriterium.
_DOB_PLACEHOLDER = date(1900, 1, 1)


def _parse_birth_date(value: str | None) -> date | None:
    """Tolerantes ISO-Parsen: 'YYYY-MM-DD' auch mit Zeitanteil, sonst None."""
    if value is None:
        return None
    text = str(value).strip()
    if len(text) < 10:
        return None
    try:
        parsed = date.fromisoformat(text[:10])
    except ValueError:
        return None
    if parsed == _DOB_PLACEHOLDER:
        return None
    return parsed


def _fuzzy_score(
    record: FuzzyRecord, candidate: FuzzyCandidate, weights: Mapping[str, float]
) -> float | None:
    """Score [0,1] oder None (Geburtsdatums-Mismatch disqualifiziert hart)."""
    record_name = normalize_name(record.name)
    candidate_name = normalize_name(candidate.name)
    if not record_name or not candidate_name:
        # Leere normalisierte Namen disqualifizieren: token_sort_ratio
        # lieferte sonst Zufalls-Scores ohne fachliche Aussage.
        return None
    parts: list[tuple[float, float]] = []  # (gewicht, teil-score)
    name_sim = fuzz.token_sort_ratio(record_name, candidate_name) / 100.0
    parts.append((float(weights["name"]), name_sim))
    record_dob = _parse_birth_date(record.birth_date)
    candidate_dob = _parse_birth_date(candidate.birth_date)
    if record_dob is not None and candidate_dob is not None:
        if record_dob != candidate_dob:
            return None
        parts.append((float(weights["birthdate"]), 1.0))
    if record.club_canonical_id is not None and candidate.club_id is not None:
        parts.append(
            (
                float(weights["club"]),
                1.0 if record.club_canonical_id == candidate.club_id else 0.0,
            )
        )
    total_weight = sum(w for w, _ in parts)
    if total_weight <= 0:
        return None
    return sum(w * s for w, s in parts) / total_weight


def resolve_fuzzy(
    record: FuzzyRecord,
    candidates: list[FuzzyCandidate],
    fuzzy_config: Mapping[str, Any],
) -> tuple[str, int | None, float | None, int | None]:
    """(status, canonical_id, score, candidate_id) fuer eine Quell-Entitaet.

    Konservativ: zwei Kandidaten ueber der auto-Schwelle sind mehrdeutig
    und werden zum review-Fall (bester Kandidat als Vorschlag), nie ein
    stiller Auto-Match auf den knapp besseren. Der Margin-Guard verlangt
    zusaetzlich einen Mindestabstand zum Zweitplatzierten: liegt der
    Zweite dichter als mapping.fuzzy.margin, wird auch ein best >= auto
    zum review-Fall.
    """
    auto = float(fuzzy_config["auto"])
    review = float(fuzzy_config["review"])
    margin = float(fuzzy_config["margin"])
    weights = fuzzy_config["weights"]
    scored: list[tuple[float, FuzzyCandidate]] = []
    for candidate in candidates:
        score = _fuzzy_score(record, candidate, weights)
        if score is not None:
            scored.append((score, candidate))
    if not scored:
        return (STATUS_UNMATCHED, None, None, None)
    scored.sort(key=lambda item: (-item[0], item[1].canonical_id))
    best_score, best = scored[0]
    second_score = scored[1][0] if len(scored) > 1 else 0.0
    if (
        best_score >= auto
        and second_score < auto
        and best_score - second_score >= margin
    ):
        return (STATUS_AUTO, best.canonical_id, best_score, None)
    if best_score >= review:
        return (STATUS_REVIEW, None, best_score, best.canonical_id)
    return (STATUS_UNMATCHED, None, None, None)


@dataclass
class DecisionStats:
    """Zaehler fuer den Manifest-Ausweis: angewendete und verwaiste
    Nutzer-Entscheidungen (Ziel-ID nicht mehr im Register)."""

    applied: int = 0
    orphaned: int = 0


def apply_decisions(
    entries: list[MapEntry],
    decisions: Mapping[DecisionKey, MappingDecision],
    register_ids: set[int],
    stats: DecisionStats | None = None,
) -> list[MapEntry]:
    """Nutzer-Entscheidungen ueberstimmen reep und Fuzzy (AR-6).

    Die kanonische Ziel-ID wird gegen das aktuelle Register validiert:
    eine entfallene ID macht den Eintrag unmatched (Log-Warnung plus
    Manifest-Zaehler), nie einen stillen Verweis ins Leere.
    """
    for entry in entries:
        decision = decisions.get(entry.key)
        if decision is None:
            continue
        if decision.action == ACTION_ABGELEHNT:
            entry.status = STATUS_UNMATCHED
            entry.canonical_id = None
        else:
            try:
                canonical = int(decision.canonical_id)  # type: ignore[arg-type]
            except (TypeError, ValueError) as exc:
                raise SnapshotError(
                    "Nutzer-Store: Entscheidung "
                    f"{decision.key} traegt keine numerische kanonische ID "
                    f"({decision.canonical_id!r})."
                ) from exc
            if (
                decision.action == ACTION_BESTAETIGT
                and entry.status == STATUS_AUTO
                and entry.canonical_id == canonical
            ):
                # Bestaetigung eines Auto-Matches (Stichprobe): Provenienz
                # bleibt auto/urspruengliche Methode — das Audit dokumentiert
                # die Pruefung, es schreibt die Herkunft nicht um.
                if stats is not None:
                    stats.applied += 1
                continue
            if canonical not in register_ids:
                log.warning(
                    "Mapping: Entscheidung %s zeigt auf die entfallene "
                    "Register-ID %s — Eintrag bleibt unmatched.",
                    decision.key,
                    canonical,
                )
                if stats is not None:
                    stats.orphaned += 1
                entry.status = STATUS_UNMATCHED
                entry.canonical_id = None
                entry.method = METHOD_USER
                entry.score = None
                entry.candidate_id = None
                continue
            entry.status = STATUS_MANUAL
            entry.canonical_id = canonical
        if stats is not None:
            stats.applied += 1
        entry.method = METHOD_USER
        entry.score = None
        entry.candidate_id = None
    return entries


def _non_empty(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_int(value: Any) -> int | None:
    """Float-tolerant: '27' und '27.0' sind dieselbe ID, '27.5' ist keine."""
    text = _non_empty(value)
    if text is None:
        return None
    try:
        return int(text)
    except ValueError:
        pass
    try:
        number = float(text)
    except ValueError:
        return None
    return int(number) if number.is_integer() else None


def _dedupe_reep_rows(frame: pl.DataFrame, origin: str) -> list[dict[str, Any]]:
    """reep-Zeilen nach reep_id dedupliziert (keep first, Log-Zaehler)."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    dropped = 0
    if frame.height:
        for row in frame.iter_rows(named=True):
            reep_id = _non_empty(row.get("reep_id"))
            if reep_id is None:
                continue
            if reep_id in seen:
                dropped += 1
                continue
            seen.add(reep_id)
            rows.append(row)
    if dropped:
        log.info(
            "Mapping: %d doppelte reep-Zeile(n) nach reep_id in %s "
            "verworfen (keep first).",
            dropped,
            origin,
        )
    return rows


def map_reep_players(
    reep_players: pl.DataFrame,
    register_player_ids: set[int],
    decisions: Mapping[DecisionKey, MappingDecision],
    stats: DecisionStats | None = None,
) -> list[MapEntry]:
    """reep-Brueckenzeilen (type=player) mit key_transfermarkt im Register.

    reep ist Mapping-Ressource: nur Zeilen, die ins Register zeigen, werden
    Map-Eintraege (auto). Die Stichprobe (AR-16) prueft diese Auto-Matches.
    """
    entries: list[MapEntry] = []
    for row in _dedupe_reep_rows(reep_players, "people.csv"):
        tm_id = _as_int(row.get("key_transfermarkt"))
        if tm_id is None or tm_id not in register_player_ids:
            continue
        entries.append(
            MapEntry(
                source=SOURCE_REEP,
                entity_type="player",
                source_entity_id=str(row["reep_id"]),
                canonical_id=tm_id,
                status=STATUS_AUTO,
                method=METHOD_REEP,
            )
        )
    return apply_decisions(entries, decisions, register_player_ids, stats)


def map_reep_sofascore_players(
    reep_players: pl.DataFrame,
    register_player_ids: set[int],
    decisions: Mapping[DecisionKey, MappingDecision],
    stats: DecisionStats | None = None,
) -> list[MapEntry]:
    """Deterministische Bruecke Sofascore-Spieler-ID -> kanonisches Register.

    reep traegt je Person die kanonische Transfermarkt-ID (key_transfermarkt)
    UND die Sofascore-ID (key_sofascore): eine Zeile mit beiden ergibt eine
    direkte Sofascore -> Transfermarkt-Zuordnung (Story 10.2, Weg 1 der
    Spieler-Bruecke). Nur Zeilen, die ins Register zeigen, werden Eintraege
    (status auto, method reep) — analog zu ``map_reep_players`` mit
    key_transfermarkt. Zeigen zwei reep-Zeilen dieselbe Sofascore-ID auf
    VERSCHIEDENE kanonische Spieler, ist das ein Widerspruch: keine der beiden
    wird persistiert (nie eine stille Fehlbruecke, AR-5). Die Sofascore-ID ist
    der source_entity_id, damit jede genau einmal in core.source_map_player
    steht (DQ-Duplikat-Schluessel source, source_entity_id).
    """
    kandidaten: dict[str, set[int]] = {}
    for row in _dedupe_reep_rows(reep_players, "people.csv"):
        sofascore_id = _non_empty(row.get("key_sofascore"))
        tm_id = _as_int(row.get("key_transfermarkt"))
        if sofascore_id is None or tm_id is None or tm_id not in register_player_ids:
            continue
        kandidaten.setdefault(sofascore_id, set()).add(tm_id)
    entries: list[MapEntry] = []
    for sofascore_id, ziele in sorted(kandidaten.items()):
        if len(ziele) != 1:
            log.warning(
                "Mapping: reep bildet die Sofascore-Spieler-ID %s auf %d "
                "verschiedene kanonische Spieler ab — keine Bruecke persistiert.",
                sofascore_id,
                len(ziele),
            )
            continue
        entries.append(
            MapEntry(
                source=SOURCE_SOFASCORE,
                entity_type="player",
                source_entity_id=sofascore_id,
                canonical_id=next(iter(ziele)),
                status=STATUS_AUTO,
                method=METHOD_REEP,
            )
        )
    return apply_decisions(entries, decisions, register_player_ids, stats)


def map_reep_teams(
    reep_teams: pl.DataFrame,
    register_club_ids: set[int],
    decisions: Mapping[DecisionKey, MappingDecision],
    stats: DecisionStats | None = None,
) -> list[MapEntry]:
    entries: list[MapEntry] = []
    for row in _dedupe_reep_rows(reep_teams, "teams.csv"):
        tm_id = _as_int(row.get("key_transfermarkt"))
        if tm_id is None or tm_id not in register_club_ids:
            continue
        entries.append(
            MapEntry(
                source=SOURCE_REEP,
                entity_type="club",
                source_entity_id=str(row["reep_id"]),
                canonical_id=tm_id,
                status=STATUS_AUTO,
                method=METHOD_REEP,
            )
        )
    return apply_decisions(entries, decisions, register_club_ids, stats)


def _reep_espn_club_bridge(
    reep_teams: pl.DataFrame, register_club_ids: set[int]
) -> dict[str, set[int]]:
    """espn-Team-ID -> Menge der Register-club_ids laut reep-Bruecke."""
    bridge: dict[str, set[int]] = {}
    if not reep_teams.height:
        return bridge
    for row in reep_teams.iter_rows(named=True):
        espn_id = _non_empty(row.get("key_espn"))
        tm_id = _as_int(row.get("key_transfermarkt"))
        if espn_id is None or tm_id is None or tm_id not in register_club_ids:
            continue
        bridge.setdefault(espn_id, set()).add(tm_id)
    return bridge


def map_espn_clubs(
    espn_teams: pl.DataFrame,
    register_clubs: pl.DataFrame,
    reep_teams: pl.DataFrame,
    decisions: Mapping[DecisionKey, MappingDecision],
    fuzzy_config: Mapping[str, Any],
    stats: DecisionStats | None = None,
) -> list[MapEntry]:
    """ESPN-Teams: reep-Bruecke zuerst, Fuzzy (nur Name) als Fallback."""
    club_ids = (
        set(register_clubs.get_column("club_id").to_list())
        if register_clubs.height
        else set()
    )
    bridge = _reep_espn_club_bridge(reep_teams, club_ids)
    candidates = [
        FuzzyCandidate(canonical_id=int(row["club_id"]), name=str(row["name"] or ""))
        for row in register_clubs.iter_rows(named=True)
    ]
    entries: list[MapEntry] = []
    for row in espn_teams.iter_rows(named=True):
        espn_id = str(row["source_entity_id"])
        name = str(row["name"] or "")
        bridged = bridge.get(espn_id, set())
        if len(bridged) == 1:
            entries.append(
                MapEntry(
                    source=SOURCE_ESPN,
                    entity_type="club",
                    source_entity_id=espn_id,
                    canonical_id=next(iter(bridged)),
                    status=STATUS_AUTO,
                    method=METHOD_REEP,
                )
            )
            continue
        # Mehrdeutige Bruecke (>1 Ziel) faellt konservativ auf Fuzzy zurueck,
        # nie auf einen stillen Auto-Match.
        status, canonical, score, candidate_id = resolve_fuzzy(
            FuzzyRecord(source_entity_id=espn_id, name=name), candidates, fuzzy_config
        )
        entries.append(
            MapEntry(
                source=SOURCE_ESPN,
                entity_type="club",
                source_entity_id=espn_id,
                canonical_id=canonical,
                status=status,
                method=METHOD_FUZZY if status in (STATUS_AUTO, STATUS_REVIEW) else None,
                score=score,
                candidate_id=candidate_id,
            )
        )
    return apply_decisions(entries, decisions, club_ids, stats)


def map_espn_games(
    espn_games: pl.DataFrame,
    register_games: pl.DataFrame,
    club_entries: list[MapEntry],
    decisions: Mapping[DecisionKey, MappingDecision],
    stats: DecisionStats | None = None,
) -> list[MapEntry]:
    """ESPN-Spiele ueber den Spiel-Index Datum + gemappte Teams (kein Fuzzy).

    Beide Teams muessen kanonisch gemappt sein (auto/manual), dann joint das
    Spiel exakt auf (Datum, Heim-club_id, Auswaerts-club_id) gegen die
    Transfermarkt-games. Ungejointe Spiele bleiben unmatched. Ein doppelter
    (Datum, Heim, Auswaerts)-Schluessel im Register ist mehrdeutig: kein
    Auto-Join, die betroffenen Spiele bleiben unmatched.
    """
    club_map = {
        e.source_entity_id: e.canonical_id
        for e in club_entries
        if e.source == SOURCE_ESPN and e.canonical_id is not None
    }
    game_index: dict[tuple[str, int, int], int] = {}
    ambiguous: set[tuple[str, int, int]] = set()
    register_game_ids: set[int] = set()
    for row in register_games.iter_rows(named=True):
        if row.get("game_id") is not None:
            register_game_ids.add(int(row["game_id"]))
        home = _as_int(row.get("home_club_id"))
        away = _as_int(row.get("away_club_id"))
        if row.get("date") is None or home is None or away is None:
            continue
        key = (str(row["date"]), home, away)
        existing = game_index.get(key)
        if existing is not None and existing != int(row["game_id"]):
            ambiguous.add(key)
            continue
        game_index[key] = int(row["game_id"])
    if ambiguous:
        log.warning(
            "Mapping: %d mehrdeutige(r) Spiel-Schluessel (Datum, Heim, "
            "Auswaerts) im Register — betroffene Spiele bleiben unmatched.",
            len(ambiguous),
        )
    entries: list[MapEntry] = []
    for row in espn_games.iter_rows(named=True):
        espn_id = str(row["source_entity_id"])
        home = club_map.get(_non_empty(row.get("home_source_entity_id")))
        away = club_map.get(_non_empty(row.get("away_source_entity_id")))
        canonical = None
        if row.get("date") is not None and home is not None and away is not None:
            key = (str(row["date"]), home, away)
            if key not in ambiguous:
                canonical = game_index.get(key)
        entries.append(
            MapEntry(
                source=SOURCE_ESPN,
                entity_type="game",
                source_entity_id=espn_id,
                canonical_id=canonical,
                status=STATUS_AUTO if canonical is not None else STATUS_UNMATCHED,
                method=METHOD_GAME_INDEX if canonical is not None else None,
            )
        )
    return apply_decisions(entries, decisions, register_game_ids, stats)


@dataclass
class MappingEntries:
    """Alle Map-Eintraege eines Builds, gruppiert nach Entitaets-Typ."""

    players: list[MapEntry] = field(default_factory=list)
    clubs: list[MapEntry] = field(default_factory=list)
    games: list[MapEntry] = field(default_factory=list)
    decision_stats: DecisionStats = field(default_factory=DecisionStats)

    @property
    def all(self) -> list[MapEntry]:
        return [*self.players, *self.clubs, *self.games]


def run_engine(
    *,
    register_players: pl.DataFrame,
    register_clubs: pl.DataFrame,
    register_games: pl.DataFrame,
    reep_players: pl.DataFrame,
    reep_teams: pl.DataFrame,
    espn_teams: pl.DataFrame,
    espn_games: pl.DataFrame,
    decisions: Mapping[DecisionKey, MappingDecision],
    mapping_config: Mapping[str, Any],
) -> MappingEntries:
    """Gesamtlauf: reep-Bruecke (player/club) und ESPN (club/game)."""
    player_ids = (
        set(register_players.get_column("player_id").to_list())
        if register_players.height
        else set()
    )
    club_ids = (
        set(register_clubs.get_column("club_id").to_list())
        if register_clubs.height
        else set()
    )
    fuzzy_config = mapping_config["fuzzy"]
    entries = MappingEntries()
    stats = entries.decision_stats
    entries.players.extend(
        map_reep_players(reep_players, player_ids, decisions, stats)
    )
    entries.clubs.extend(map_reep_teams(reep_teams, club_ids, decisions, stats))
    espn_club_entries = map_espn_clubs(
        espn_teams, register_clubs, reep_teams, decisions, fuzzy_config, stats
    )
    entries.clubs.extend(espn_club_entries)
    entries.games.extend(
        map_espn_games(espn_games, register_games, espn_club_entries, decisions, stats)
    )
    return entries
