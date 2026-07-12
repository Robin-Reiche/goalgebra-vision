"""Mapping-Report und Queue (FR-46, AR-16): Zaehlung, Stichprobe, Felder."""

import duckdb
import pytest
from snapshot_fixtures import MAPPING_CONFIG, seed_mapping_raw

from squadvector_pipeline.mapping.engine import (
    METHOD_FUZZY,
    METHOD_REEP,
    STATUS_AUTO,
    STATUS_REVIEW,
    MapEntry,
    MappingEntries,
)
from squadvector_pipeline.mapping.ingest import run_ingest
from squadvector_pipeline.mapping.report import (
    CASE_AUDIT_SAMPLE,
    CASE_REVIEW,
    build_outputs,
    write_mapping_tables,
)

CUTOFF = "2026-07-12T00:00:00+00:00"


@pytest.fixture
def ingest(tmp_path):
    d = tmp_path / "data"
    d.mkdir()
    seed_mapping_raw(d)
    return run_ingest(d, MAPPING_CONFIG)


def _entries(auto_count: int = 3) -> MappingEntries:
    entries = MappingEntries()
    entries.players = [
        MapEntry("reep", "player", f"reep_p{i}", 10, STATUS_AUTO, METHOD_REEP)
        for i in range(auto_count)
    ]
    entries.clubs = [
        MapEntry("espn", "club", "131", None, STATUS_REVIEW, METHOD_FUZZY, 0.91, 15)
    ]
    return entries


def test_report_rows_count_status_and_match_rate(ingest):
    outputs = build_outputs(
        _entries(), ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    by_key = {(r["source_pair"], r["entity_type"]): r for r in outputs.report_rows}
    # reep-Semantik (Register-Nenner): 2 Register-Spieler, alle 3 Eintraege
    # bruecken auf ID 10 -> 1 von 2 Register-Spielern hat eine Bruecke.
    reep = by_key[("reep-transfermarkt", "player")]
    assert (reep["total"], reep["auto"], reep["match_rate"]) == (2, 3, 0.5)
    assert reep["unmatched"] == 1  # Register-Spieler 11 ohne Bruecke
    espn = by_key[("espn-transfermarkt", "club")]
    assert (espn["total"], espn["review"], espn["match_rate"]) == (1, 1, 0.0)


def test_reep_rate_drops_for_register_players_without_bridge(ingest):
    # Konstruktionsbedingt waere die source-seitige Rate immer 1,0: der
    # Register-Spieler 11 ohne Bruecke muss die Kennzahl senken.
    entries = MappingEntries()
    entries.players = [
        MapEntry("reep", "player", "reep_p1", 10, STATUS_AUTO, METHOD_REEP)
    ]
    outputs = build_outputs(
        entries, ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    row = next(
        r
        for r in outputs.report_rows
        if r["source_pair"] == "reep-transfermarkt" and r["entity_type"] == "player"
    )
    assert row["match_rate"] == 0.5  # 1 von 2 Register-Spielern gebrueckt
    assert row["total"] == 2
    assert row["unmatched"] == 1
    # Es entstehen KEINE unmatched-Zeilen je Register-Spieler: nur der
    # eine Brueckeneintrag existiert als Map-Eintrag.
    assert len(entries.all) == 1


def test_sample_draws_all_when_fewer_than_minimum(ingest):
    outputs = build_outputs(
        _entries(auto_count=3),
        ingest,
        snapshot_id="0001_20260712",
        cutoff_utc=CUTOFF,
        sample_size=50,
    )
    sample = next(
        r for r in outputs.sample_rows if r["source_pair"] == "reep-transfermarkt"
    )
    assert sample["sample_size"] == 3  # weniger als 50 Auto-Matches: alle
    assert sample["planned_size"] == 50
    assert sample["auto_total"] == 3
    assert sample["drawn_at_utc"] == CUTOFF


def test_sample_is_deterministic_per_snapshot_id(ingest):
    entries = _entries(auto_count=80)
    a = build_outputs(
        entries, ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    b = build_outputs(
        entries, ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    c = build_outputs(
        entries, ingest, snapshot_id="0002_20260713", cutoff_utc=CUTOFF, sample_size=50
    )
    ids = lambda o: [q.case_id for q in o.queue_cases if q.case_type == CASE_AUDIT_SAMPLE]
    assert ids(a) == ids(b)  # gleicher Seed -> gleiche Ziehung
    assert len(ids(a)) == 50
    assert ids(a) != ids(c)  # andere snapshot_id -> anderer Seed


def test_queue_cases_carry_german_side_by_side_fields(ingest):
    outputs = build_outputs(
        _entries(), ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    review = next(q for q in outputs.queue_cases if q.case_type == CASE_REVIEW)
    assert review.source == "espn"
    assert review.candidate_id == 15
    assert review.candidate_label == "Bayer 04 Leverkusen"
    fields = {f["label"]: f for f in review.fields}
    name = fields["Name"]
    assert name["weicht_ab"] is True  # "Bayer Leverkusen" vs "Bayer 04 Leverkusen"
    assert name["werte"][0]["quelle"] == "espn"
    stadion = fields["Stadion"]
    assert stadion["werte"][0]["abgedeckt"] is False  # ESPN traegt kein Stadion
    assert stadion["werte"][1]["wert"] == "BayArena"


def test_reep_player_sample_marks_verein_not_covered(ingest):
    entries = MappingEntries()
    entries.players = [MapEntry("reep", "player", "reep_p1", 10, STATUS_AUTO, METHOD_REEP)]
    outputs = build_outputs(
        entries, ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    sample = next(q for q in outputs.queue_cases if q.case_type == CASE_AUDIT_SAMPLE)
    fields = {f["label"]: f for f in sample.fields}
    assert fields["Verein"]["werte"][0]["abgedeckt"] is False  # reep: kein Verein
    assert fields["Verein"]["werte"][1]["wert"] == "FC Bayern München"
    assert fields["Geburtsdatum"]["weicht_ab"] is False  # identisches Datum
    assert fields["Verein"]["weicht_ab"] is False  # einseitig: kein "weicht ab"


def test_write_mapping_tables_creates_snapshot_tables(ingest):
    entries = _entries()
    outputs = build_outputs(
        entries, ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    con = duckdb.connect(":memory:")
    try:
        for schema in ("core", "meta"):
            con.execute(f"CREATE SCHEMA {schema}")
        write_mapping_tables(con, entries, outputs)
        statuses = dict(
            con.execute(
                "SELECT status, count(*) FROM core.source_map_player GROUP BY status"
            ).fetchall()
        )
        assert statuses == {"auto": 3}
        queue_types = dict(
            con.execute(
                "SELECT case_type, count(*) FROM meta.mapping_queue GROUP BY case_type"
            ).fetchall()
        )
        assert queue_types["review"] == 1
        assert queue_types["audit_sample"] == 3
        report = con.execute("SELECT count(*) FROM meta.mapping_report").fetchone()[0]
        assert report >= 2
    finally:
        con.close()


def test_manifest_summary_shape(ingest):
    outputs = build_outputs(
        _entries(), ingest, snapshot_id="0001_20260712", cutoff_utc=CUTOFF, sample_size=50
    )
    summary = outputs.manifest_summary()
    assert summary["pairs"]["reep-transfermarkt"]["player"]["auto"] == 3
    assert summary["queue"]["review"] == 1
    assert summary["queue"]["audit_sample"] == 3
