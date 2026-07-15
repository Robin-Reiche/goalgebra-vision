"""Mapping-Engine (FR-46): Reihenfolge Store > reep > Fuzzy, Schwellen, Spiele."""

import polars as pl
import pytest

from squadvector_core.userstore import MappingDecision
from squadvector_pipeline.snapshot import SnapshotError
from squadvector_pipeline.mapping.engine import (
    METHOD_FUZZY,
    METHOD_GAME_INDEX,
    METHOD_REEP,
    METHOD_USER,
    STATUS_AUTO,
    STATUS_MANUAL,
    STATUS_REVIEW,
    STATUS_UNMATCHED,
    DecisionStats,
    FuzzyCandidate,
    FuzzyRecord,
    MapEntry,
    apply_decisions,
    map_espn_clubs,
    map_espn_games,
    map_reep_players,
    resolve_fuzzy,
    validate_mapping_config,
)

FUZZY = {
    "auto": 0.92,
    "review": 0.80,
    "margin": 0.04,
    "weights": {"name": 0.70, "birthdate": 0.20, "club": 0.10},
}
REGISTER = {
    "competitions": ["GB1", "ES1", "L1", "IT1", "FR1", "L2", "L3"],
    "min_season": 2021,
}
MAPPING = {"fuzzy": FUZZY, "audit_sample_size": 50, "register": REGISTER}


def _decision(source, entity_id, entity_type, action, canonical=None, id=1):
    return MappingDecision(
        id=id,
        entity_type=entity_type,
        source=source,
        source_entity_id=entity_id,
        action=action,
        canonical_id=canonical,
        created_at="2026-07-12T00:00:00+00:00",
        decided_by="app",
    )


# --- Config-Validierung (AR-13) ----------------------------------------


def test_validate_mapping_config_accepts_defaults():
    assert validate_mapping_config({"mapping": MAPPING}) == MAPPING


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda m: m.pop("fuzzy"), "mapping.fuzzy"),
        (lambda m: m["fuzzy"].update(auto=1.5), "zwischen 0 und 1"),
        (lambda m: m["fuzzy"].update(review=0.95), "nicht ueber"),
        (lambda m: m["fuzzy"].pop("margin"), "margin"),
        (lambda m: m["fuzzy"].update(margin=-0.1), "zwischen 0 und 1"),
        (lambda m: m["fuzzy"]["weights"].update(name=0), "groesser 0"),
        (lambda m: m["fuzzy"]["weights"].update(tippfehler=1), "unbekannt"),
        (lambda m: m.update(audit_sample_size=0), "Ganzzahl >= 1"),
        (lambda m: m.update(extra=1), "unbekannt"),
        (lambda m: m.pop("register"), "mapping.register"),
        (lambda m: m["register"].update(competitions=[]), "nicht-leere Liste"),
        (lambda m: m["register"].update(competitions=["L1", ""]), "nicht-leere Liste"),
        (lambda m: m["register"].update(min_season="2021"), "Jahreszahl"),
        (lambda m: m["register"].update(tippfehler=1), "unbekannt"),
    ],
)
def test_validate_mapping_config_rejects_broken_sections(mutate, message):
    import copy

    mapping = copy.deepcopy(MAPPING)
    mutate(mapping)
    with pytest.raises(SnapshotError, match=message):
        validate_mapping_config({"mapping": mapping})


# --- Fuzzy-Score und Schwellen ------------------------------------------


def test_fuzzy_exact_name_dob_club_is_auto():
    record = FuzzyRecord("s1", "Jamal Musiala", "2003-02-26", 27)
    candidates = [FuzzyCandidate(10, "Jamal Musiala", "2003-02-26", 27)]
    status, canonical, score, _ = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_AUTO
    assert canonical == 10
    assert score == pytest.approx(1.0)


def test_fuzzy_birthdate_mismatch_disqualifies_hard():
    record = FuzzyRecord("s1", "Jamal Musiala", "2001-01-01", None)
    candidates = [FuzzyCandidate(10, "Jamal Musiala", "2003-02-26", None)]
    status, canonical, score, candidate = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_UNMATCHED
    assert canonical is None and score is None and candidate is None


def test_fuzzy_missing_birthdate_is_neutral():
    # Fehlendes Geburtsdatum faellt raus, der Rest renormalisiert: exakter
    # Name allein traegt dann den vollen Score.
    record = FuzzyRecord("s1", "Jamal Musiala", None, None)
    candidates = [FuzzyCandidate(10, "Jamal Musiala", "2003-02-26", None)]
    status, canonical, score, _ = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_AUTO
    assert score == pytest.approx(1.0)


def test_fuzzy_between_thresholds_is_review_with_candidate():
    record = FuzzyRecord("s1", "Bayer Leverkusen", None, None)
    candidates = [FuzzyCandidate(15, "Bayer 04 Leverkusen", None, None)]
    status, canonical, score, candidate = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_REVIEW
    assert canonical is None  # review haengt an keiner Entitaet
    assert candidate == 15
    assert 0.80 <= score < 0.92


def test_fuzzy_below_review_is_unmatched():
    record = FuzzyRecord("s1", "Etwas voellig anderes", None, None)
    candidates = [FuzzyCandidate(15, "Bayer 04 Leverkusen", None, None)]
    status, canonical, _, candidate = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_UNMATCHED
    assert canonical is None and candidate is None


def test_fuzzy_two_auto_candidates_are_ambiguous_review():
    # Konservativ: zwei Kandidaten ueber der auto-Schwelle -> review.
    record = FuzzyRecord("s1", "FC Bayern", None, None)
    candidates = [
        FuzzyCandidate(1, "FC Bayern", None, None),
        FuzzyCandidate(2, "FC. Bayern", None, None),  # normalisiert identisch
    ]
    status, canonical, _, candidate = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_REVIEW
    assert canonical is None
    assert candidate == 1  # bester Kandidat als Vorschlag (deterministisch)


def test_fuzzy_club_context_acts_as_bonus():
    # Gleicher Name, aber falscher Vereins-Kontext drueckt den Score unter
    # auto (0.70*name + 0.10*0 / 0.80 = 0.875 -> review).
    record = FuzzyRecord("s1", "Jan Mueller", None, 99)
    candidates = [FuzzyCandidate(10, "Jan Mueller", None, 27)]
    status, _, score, _ = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_REVIEW
    assert score == pytest.approx(0.875)


def test_fuzzy_empty_normalized_names_disqualify():
    # Leere normalisierte Namen (auch nur Sonderzeichen) liefern keinen Score.
    candidates = [FuzzyCandidate(10, "Jamal Musiala", None, None)]
    status, canonical, score, candidate = resolve_fuzzy(
        FuzzyRecord("s1", "", None, None), candidates, FUZZY
    )
    assert (status, canonical, score, candidate) == (STATUS_UNMATCHED, None, None, None)
    status, _, _, _ = resolve_fuzzy(
        FuzzyRecord("s1", "Jamal Musiala", None, None),
        [FuzzyCandidate(10, "...", None, None)],  # normalisiert leer
        FUZZY,
    )
    assert status == STATUS_UNMATCHED


def test_fuzzy_margin_guard_demotes_close_second_to_review():
    # Best 1.0 (>= auto), Zweiter 0.875 (< auto): Abstand 0.125. Mit margin
    # 0.15 (analog 0.93 vs. 0.91 bei margin 0.04) wird das review, mit
    # margin 0.04 bleibt es auto.
    record = FuzzyRecord("s1", "Jan Mueller", None, 27)
    candidates = [
        FuzzyCandidate(10, "Jan Mueller", None, 27),
        FuzzyCandidate(11, "Jan Mueller", None, 99),
    ]
    tight = {**FUZZY, "margin": 0.15}
    status, canonical, _, candidate = resolve_fuzzy(record, candidates, tight)
    assert status == STATUS_REVIEW
    assert canonical is None
    assert candidate == 10  # bester Kandidat bleibt der Vorschlag
    status, canonical, _, _ = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_AUTO
    assert canonical == 10


def test_fuzzy_dob_format_difference_is_tolerated():
    # ISO-Datum mit Zeitanteil vs. reines Datum: gleicher Tag, kein Mismatch.
    record = FuzzyRecord("s1", "Jamal Musiala", "2003-02-26T00:00:00", None)
    candidates = [FuzzyCandidate(10, "Jamal Musiala", "2003-02-26", None)]
    status, canonical, score, _ = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_AUTO
    assert canonical == 10
    assert score == pytest.approx(1.0)


def test_fuzzy_dob_placeholder_1900_counts_as_missing():
    # '1900-01-01' ist ein bekannter Platzhalter: neutral, nie ein Mismatch.
    record = FuzzyRecord("s1", "Jamal Musiala", "1900-01-01", None)
    candidates = [FuzzyCandidate(10, "Jamal Musiala", "2003-02-26", None)]
    status, canonical, _, _ = resolve_fuzzy(record, candidates, FUZZY)
    assert status == STATUS_AUTO
    assert canonical == 10


# --- reep-Bruecke --------------------------------------------------------


def test_map_reep_players_bridges_only_register_ids():
    reep = pl.DataFrame(
        {
            "reep_id": ["reep_p1", "reep_p2"],
            "type": ["player", "player"],
            "name": ["Jamal Musiala", "Unbekannt"],
            "date_of_birth": ["2003-02-26", "1990-01-01"],
            "key_transfermarkt": ["10", "999999"],
            "key_espn": [None, None],
        }
    )
    entries = map_reep_players(reep, {10, 11}, {})
    assert len(entries) == 1
    entry = entries[0]
    assert (entry.status, entry.method, entry.canonical_id) == (
        STATUS_AUTO,
        METHOD_REEP,
        10,
    )


def test_map_reep_players_dedupes_by_reep_id_and_parses_float_keys():
    # Doppelte reep_id: keep first. key_transfermarkt '10.0' zaehlt als 10.
    reep = pl.DataFrame(
        {
            "reep_id": ["reep_p1", "reep_p1", "reep_p4"],
            "type": ["player", "player", "player"],
            "name": ["Jamal Musiala", "Jamal Musiala", "Florian Wirtz"],
            "date_of_birth": ["2003-02-26", "2003-02-26", "2003-05-03"],
            "key_transfermarkt": ["10", "11", "11.0"],
            "key_espn": [None, None, None],
        }
    )
    entries = map_reep_players(reep, {10, 11}, {})
    assert [(e.source_entity_id, e.canonical_id) for e in entries] == [
        ("reep_p1", 10),  # keep first: die zweite reep_p1-Zeile faellt weg
        ("reep_p4", 11),  # float-tolerant geparst
    ]


# --- Nutzer-Entscheidungen ueberstimmen (AR-6) ---------------------------


def test_decision_confirms_overrides_to_manual():
    entries = [
        MapEntry("espn", "club", "132", None, STATUS_REVIEW, METHOD_FUZZY, 0.9, 27)
    ]
    decisions = {("espn", "132", "club"): _decision("espn", "132", "club", "bestaetigt", "27")}
    stats = DecisionStats()
    apply_decisions(entries, decisions, {27, 15}, stats)
    assert entries[0].status == STATUS_MANUAL
    assert entries[0].canonical_id == 27
    assert entries[0].method == METHOD_USER
    assert entries[0].candidate_id is None
    assert (stats.applied, stats.orphaned) == (1, 0)


def test_decision_reject_overrides_to_unmatched():
    entries = [MapEntry("reep", "player", "reep_p1", 10, STATUS_AUTO, METHOD_REEP)]
    decisions = {
        ("reep", "reep_p1", "player"): _decision("reep", "reep_p1", "player", "abgelehnt")
    }
    apply_decisions(entries, decisions, {10})
    assert entries[0].status == STATUS_UNMATCHED
    assert entries[0].canonical_id is None
    assert entries[0].method == METHOD_USER


def test_decision_on_vanished_register_id_stays_unmatched(caplog):
    # Store-Override gegen das Register validiert: die entfallene Ziel-ID
    # macht den Eintrag unmatched (Warnung plus orphaned-Zaehler).
    entries = [
        MapEntry("espn", "club", "132", None, STATUS_REVIEW, METHOD_FUZZY, 0.9, 27)
    ]
    decisions = {
        ("espn", "132", "club"): _decision("espn", "132", "club", "manuell", "424242")
    }
    stats = DecisionStats()
    with caplog.at_level("WARNING", logger="squadvector.mapping"):
        apply_decisions(entries, decisions, {27, 15}, stats)
    assert entries[0].status == STATUS_UNMATCHED
    assert entries[0].canonical_id is None
    assert (stats.applied, stats.orphaned) == (0, 1)
    assert any("entfallene" in rec.message for rec in caplog.records)


def test_confirmed_auto_match_keeps_auto_provenance():
    # Bestaetigung eines Auto-Matches (Stichprobe): Status/Methode bleiben
    # auto/reep — das Audit schreibt die Herkunft nicht auf manual/user um.
    entries = [MapEntry("reep", "player", "reep_p1", 10, STATUS_AUTO, METHOD_REEP)]
    decisions = {
        ("reep", "reep_p1", "player"): _decision(
            "reep", "reep_p1", "player", "bestaetigt", "10"
        )
    }
    stats = DecisionStats()
    apply_decisions(entries, decisions, {10}, stats)
    assert entries[0].status == STATUS_AUTO
    assert entries[0].method == METHOD_REEP
    assert entries[0].canonical_id == 10
    assert (stats.applied, stats.orphaned) == (1, 0)


def test_decision_overrides_reep_bridge_manual_target():
    # Store > reep: die manuelle Zuordnung gewinnt gegen die Bruecke.
    reep = pl.DataFrame(
        {
            "reep_id": ["reep_p1"],
            "type": ["player"],
            "name": ["Jamal Musiala"],
            "date_of_birth": ["2003-02-26"],
            "key_transfermarkt": ["10"],
            "key_espn": [None],
        }
    )
    decisions = {
        ("reep", "reep_p1", "player"): _decision("reep", "reep_p1", "player", "manuell", "11")
    }
    entries = map_reep_players(reep, {10, 11}, decisions)
    assert entries[0].canonical_id == 11
    assert entries[0].status == STATUS_MANUAL


# --- ESPN-Clubs: Bruecke zuerst, Fuzzy als Fallback ----------------------


def _register_clubs():
    return pl.DataFrame(
        {
            "club_id": [27, 15],
            "name": ["FC Bayern München", "Bayer 04 Leverkusen"],
            "club_code": ["fcb", "b04"],
            "competition_id": ["L1", "L1"],
            "stadium_name": ["Allianz Arena", "BayArena"],
            "last_season": [2024, 2024],
        }
    )


def _reep_teams():
    return pl.DataFrame(
        {
            "reep_id": ["reep_t1"],
            "name": ["Bayern Munich"],
            "country": ["Germany"],
            "stadium": ["Allianz Arena"],
            "key_transfermarkt": ["27"],
            "key_espn": ["132"],
        }
    )


def test_map_espn_clubs_bridge_beats_fuzzy_and_fuzzy_falls_back():
    espn = pl.DataFrame(
        {"source_entity_id": ["132", "131"], "name": ["Bayern Munich", "Bayer Leverkusen"]}
    )
    entries = map_espn_clubs(espn, _register_clubs(), _reep_teams(), {}, FUZZY)
    by_id = {e.source_entity_id: e for e in entries}
    assert by_id["132"].status == STATUS_AUTO
    assert by_id["132"].method == METHOD_REEP
    assert by_id["132"].canonical_id == 27
    assert by_id["131"].status == STATUS_REVIEW
    assert by_id["131"].candidate_id == 15


# --- ESPN-Spiele: Datum + gemappte Teams (kein Fuzzy) --------------------


def _register_games():
    return pl.DataFrame(
        {
            "game_id": [500],
            "competition_id": ["L1"],
            "season": [2024],
            "round": ["1. Matchday"],
            "date": [pl.date(2024, 8, 24)],
            "home_club_id": [27],
            "away_club_id": [15],
            "home_club_name": ["FC Bayern München"],
            "away_club_name": ["Bayer 04 Leverkusen"],
            "competition_type": ["domestic_league"],
        }
    )


def _espn_games():
    return pl.DataFrame(
        {
            "source_entity_id": ["900", "901"],
            "league": ["ger.1", "ger.1"],
            "date": [pl.date(2024, 8, 24), pl.date(2024, 9, 1)],
            "home_source_entity_id": ["132", "132"],
            "away_source_entity_id": ["131", "131"],
            "home_name": ["Bayern Munich", "Bayern Munich"],
            "away_name": ["Bayer Leverkusen", "Bayer Leverkusen"],
        }
    )


def test_map_espn_games_joins_over_date_and_mapped_teams():
    club_entries = [
        MapEntry("espn", "club", "132", 27, STATUS_AUTO, METHOD_REEP),
        MapEntry("espn", "club", "131", 15, STATUS_MANUAL, METHOD_USER),
    ]
    entries = map_espn_games(_espn_games(), _register_games(), club_entries, {})
    by_id = {e.source_entity_id: e for e in entries}
    assert by_id["900"].status == STATUS_AUTO
    assert by_id["900"].canonical_id == 500
    assert by_id["900"].method == METHOD_GAME_INDEX
    # Kein TM-Spiel am 2024-09-01: bleibt unmatched, haengt an nichts.
    assert by_id["901"].status == STATUS_UNMATCHED
    assert by_id["901"].canonical_id is None


def test_map_espn_games_unmapped_team_stays_unmatched():
    club_entries = [MapEntry("espn", "club", "132", 27, STATUS_AUTO, METHOD_REEP)]
    entries = map_espn_games(_espn_games(), _register_games(), club_entries, {})
    assert all(e.status == STATUS_UNMATCHED for e in entries)


def test_map_espn_games_ambiguous_register_key_is_no_auto_join(caplog):
    # Zwei Register-Spiele mit identischem (Datum, Heim, Auswaerts):
    # mehrdeutig, kein Auto-Join — das ESPN-Spiel bleibt unmatched.
    register = pl.DataFrame(
        {
            "game_id": [500, 599],
            "competition_id": ["L1", "L1"],
            "season": [2024, 2024],
            "round": ["1. Matchday", "Nachholspiel"],
            "date": [pl.date(2024, 8, 24), pl.date(2024, 8, 24)],
            "home_club_id": [27, 27],
            "away_club_id": [15, 15],
            "home_club_name": ["FC Bayern München", "FC Bayern München"],
            "away_club_name": ["Bayer 04 Leverkusen", "Bayer 04 Leverkusen"],
            "competition_type": ["domestic_league", "domestic_league"],
        }
    )
    club_entries = [
        MapEntry("espn", "club", "132", 27, STATUS_AUTO, METHOD_REEP),
        MapEntry("espn", "club", "131", 15, STATUS_AUTO, METHOD_REEP),
    ]
    with caplog.at_level("WARNING", logger="squadvector.mapping"):
        entries = map_espn_games(_espn_games(), register, club_entries, {})
    by_id = {e.source_entity_id: e for e in entries}
    assert by_id["900"].status == STATUS_UNMATCHED
    assert by_id["900"].canonical_id is None
    assert any("mehrdeutige" in rec.message for rec in caplog.records)


# --- Sofascore-Spieler-Bruecke (Story 10.2) ----------------------------------

from squadvector_pipeline.mapping.engine import (  # noqa: E402
    SOURCE_SOFASCORE,
    map_reep_sofascore_players,
)


def _reep_people(rows):
    return pl.DataFrame(
        rows,
        schema={
            "reep_id": pl.Utf8,
            "type": pl.Utf8,
            "name": pl.Utf8,
            "date_of_birth": pl.Utf8,
            "key_transfermarkt": pl.Utf8,
            "key_espn": pl.Utf8,
            "key_sofascore": pl.Utf8,
        },
    )


def test_map_reep_sofascore_bridges_registered_players():
    frame = _reep_people(
        [
            {"reep_id": "p1", "type": "player", "name": "Musiala",
             "date_of_birth": "2003-02-26", "key_transfermarkt": "10",
             "key_espn": None, "key_sofascore": "934099"},
            # key_sofascore vorhanden, aber TM-ID nicht im Register -> keine Zeile.
            {"reep_id": "p2", "type": "player", "name": "Fremd",
             "date_of_birth": None, "key_transfermarkt": "999", "key_espn": None,
             "key_sofascore": "555"},
            # ohne key_sofascore -> keine Sofascore-Bruecke.
            {"reep_id": "p3", "type": "player", "name": "Ohne SS",
             "date_of_birth": None, "key_transfermarkt": "11", "key_espn": None,
             "key_sofascore": None},
        ]
    )
    entries = map_reep_sofascore_players(frame, {10, 11}, {}, None)
    assert len(entries) == 1
    entry = entries[0]
    assert entry.source == SOURCE_SOFASCORE
    assert entry.entity_type == "player"
    assert entry.source_entity_id == "934099"
    assert entry.canonical_id == 10
    assert entry.status == STATUS_AUTO
    assert entry.method == METHOD_REEP


def test_map_reep_sofascore_drops_conflicting_key():
    """Zeigt eine Sofascore-ID auf zwei kanonische Spieler, wird keine Bruecke
    persistiert (nie eine stille Fehlbruecke)."""
    frame = _reep_people(
        [
            {"reep_id": "p1", "type": "player", "name": "A",
             "date_of_birth": None, "key_transfermarkt": "10", "key_espn": None,
             "key_sofascore": "777"},
            {"reep_id": "p2", "type": "player", "name": "B",
             "date_of_birth": None, "key_transfermarkt": "11", "key_espn": None,
             "key_sofascore": "777"},
        ]
    )
    entries = map_reep_sofascore_players(frame, {10, 11}, {}, None)
    assert entries == []
