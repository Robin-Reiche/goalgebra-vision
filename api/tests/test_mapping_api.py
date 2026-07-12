"""Mapping-API (FR-46, AR-6, AR-11): Queue-Overlay, Entscheidungen, Report."""

import json
import os

import duckdb
from fastapi.testclient import TestClient

from squadvector_api.main import app
from squadvector_core.userstore import all_decisions, connect_for_api

client = TestClient(app)

CUTOFF = "2026-07-12T03:00:00+00:00"


def _fields(quelle, name_quelle, name_kandidat, weicht_ab=True):
    return json.dumps(
        [
            {
                "label": "Name",
                "werte": [
                    {"quelle": quelle, "wert": name_quelle, "abgedeckt": True},
                    {"quelle": "transfermarkt", "wert": name_kandidat, "abgedeckt": True},
                ],
                "weicht_ab": weicht_ab,
            },
            {
                "label": "Stadion",
                "werte": [
                    {"quelle": quelle, "wert": None, "abgedeckt": False},
                    {"quelle": "transfermarkt", "wert": "BayArena", "abgedeckt": True},
                ],
                "weicht_ab": False,
            },
        ],
        ensure_ascii=False,
    )


def _make_snapshot(data_dir, version="0001_20260712", with_mapping=True):
    snap_dir = data_dir / "snapshots" / version
    (snap_dir / "models").mkdir(parents=True)
    con = duckdb.connect(str(snap_dir / "squadvector.duckdb"))
    try:
        for schema in ("core", "stats", "ml", "meta"):
            con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
        con.execute("CREATE TABLE meta.parameters (key VARCHAR, value_json VARCHAR)")
        if with_mapping:
            con.execute("CREATE TABLE core.player (player_id BIGINT, name VARCHAR)")
            con.execute("INSERT INTO core.player VALUES (10, 'Jamal Musiala')")
            con.execute("CREATE TABLE core.club (club_id BIGINT, name VARCHAR)")
            con.execute(
                "INSERT INTO core.club VALUES (27, 'FC Bayern München'), "
                "(15, 'Bayer 04 Leverkusen')"
            )
            con.execute("CREATE TABLE core.game (game_id BIGINT)")
            con.execute("INSERT INTO core.game VALUES (500)")
            con.execute(
                "CREATE TABLE meta.mapping_queue ("
                "case_id VARCHAR, case_type VARCHAR, source_pair VARCHAR, "
                "source VARCHAR, entity_type VARCHAR, source_entity_id VARCHAR, "
                "source_label VARCHAR, candidate_id BIGINT, candidate_label VARCHAR, "
                "score DOUBLE, method VARCHAR, fields_json VARCHAR)"
            )
            con.execute(
                "INSERT INTO meta.mapping_queue VALUES "
                "('review:espn:club:131', 'review', 'espn-transfermarkt', 'espn', "
                "'club', '131', 'Bayer Leverkusen', 15, 'Bayer 04 Leverkusen', 0.91, "
                f"'fuzzy', '{_fields('espn', 'Bayer Leverkusen', 'Bayer 04 Leverkusen')}'), "
                "('audit_sample:reep:player:reep_p1', 'audit_sample', "
                "'reep-transfermarkt', 'reep', 'player', 'reep_p1', 'Jamal Musiala', "
                "10, 'Jamal Musiala', NULL, 'reep', "
                f"'{_fields('reep', 'Jamal Musiala', 'Jamal Musiala', False)}')"
            )
            con.execute(
                "CREATE TABLE meta.mapping_report ("
                "source_pair VARCHAR, entity_type VARCHAR, total BIGINT, "
                "auto BIGINT, review BIGINT, manual BIGINT, unmatched BIGINT, "
                "match_rate DOUBLE)"
            )
            con.execute(
                "INSERT INTO meta.mapping_report VALUES "
                "('espn-transfermarkt', 'club', 2, 1, 1, 0, 0, 0.5), "
                "('reep-transfermarkt', 'player', 1, 1, 0, 0, 0, 1.0)"
            )
            con.execute(
                "CREATE TABLE meta.mapping_sample ("
                "source_pair VARCHAR, sample_size BIGINT, planned_size BIGINT, "
                "auto_total BIGINT, drawn_at_utc VARCHAR)"
            )
            con.execute(
                "INSERT INTO meta.mapping_sample VALUES "
                "('espn-transfermarkt', 1, 50, 1, '" + CUTOFF + "'), "
                "('reep-transfermarkt', 1, 50, 1, '" + CUTOFF + "')"
            )
    finally:
        con.close()
    manifest = {
        "snapshot_id": version,
        "schema_version": 1,
        "cutoff_utc": CUTOFF,
        "sources": [],
        "coverage": {},
        "parameters": {},
    }
    (snap_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )
    pointer = data_dir / "snapshots" / "active.json"
    pointer.write_text(json.dumps({"version": version}), encoding="utf-8")
    return snap_dir


def test_queue_without_snapshot_is_defined_null():
    response = client.get("/api/mapping/queue")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert body["meta"]["snapshot_id"] is None
    assert body["meta"]["data_status"] == "Kein Snapshot aktiv"


def test_queue_returns_cases_with_german_labels_and_fields(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    response = client.get("/api/mapping/queue")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["offene_gesamt"] == 2
    review = data["cases"][0]
    assert review["case_type"] == "review"
    assert review["case_type_label"] == "Prüffall"
    assert review["entity_type_label"] == "Verein"
    assert review["method_label"] == "Fuzzy-Vorschlag"
    name_field = review["fields"][0]
    assert name_field["weicht_ab"] is True
    assert name_field["werte"][0]["quelle"] == "espn"
    stadion_field = review["fields"][1]
    assert stadion_field["werte"][0]["abgedeckt"] is False


def test_queue_get_is_read_only_and_survives_read_only_data_dir(isolated_data_dir):
    # GETs oeffnen den Store nie im Schreibmodus (AR-6): fehlende app.db ist
    # der leere Overlay, ein read-only DATA_DIR bricht nichts.
    _make_snapshot(isolated_data_dir)
    os.chmod(isolated_data_dir, 0o555)
    try:
        queue = client.get("/api/mapping/queue")
        report = client.get("/api/mapping/report")
    finally:
        os.chmod(isolated_data_dir, 0o755)
    assert queue.status_code == 200
    assert queue.json()["data"]["offene_gesamt"] == 2
    assert report.status_code == 200
    assert report.json()["data"] is not None
    assert not (isolated_data_dir / "app.db").exists()


def test_queue_limit_and_offset_page_over_full_overlay(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    page1 = client.get("/api/mapping/queue", params={"limit": 1}).json()["data"]
    assert page1["offene_gesamt"] == 2  # Count ueber den vollen Overlay
    assert len(page1["cases"]) == 1
    page2 = client.get(
        "/api/mapping/queue", params={"limit": 1, "offset": 1}
    ).json()["data"]
    assert page2["offene_gesamt"] == 2
    assert len(page2["cases"]) == 1
    assert page2["cases"][0]["case_id"] != page1["cases"][0]["case_id"]
    # Ungueltige Parameter sind 422, kein 500.
    assert client.get("/api/mapping/queue", params={"limit": 0}).status_code == 422
    assert client.get("/api/mapping/queue", params={"offset": -1}).status_code == 422


def test_queue_on_old_snapshot_without_mapping_tables(isolated_data_dir):
    _make_snapshot(isolated_data_dir, with_mapping=False)
    response = client.get("/api/mapping/queue")
    assert response.status_code == 200
    body = response.json()
    assert body["data"] is None
    assert "keinen Mapping-Bericht" in body["meta"]["data_status"]


def test_decision_confirm_appends_and_hides_case(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "espn",
            "entity_type": "club",
            "source_entity_id": "131",
            "action": "bestaetigt",
        },
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["canonical_id"] == "15"  # Kandidat aus der Queue
    assert data["vermerk"] == "Gespeichert, greift ab dem nächsten Build."

    # Append-only im Store, Fall sofort aus der Queue (Overlay).
    store = connect_for_api(isolated_data_dir)
    try:
        assert len(all_decisions(store)) == 1
    finally:
        store.close()
    queue = client.get("/api/mapping/queue").json()["data"]
    assert queue["offene_gesamt"] == 1
    assert all(c["source_entity_id"] != "131" for c in queue["cases"])


def test_decision_confirm_with_divergent_target_is_422(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    payload = {
        "source": "espn",
        "entity_type": "club",
        "source_entity_id": "131",
        "action": "bestaetigt",
        "canonical_id": "27",  # weicht vom Kandidaten (15) ab
    }
    response = client.post("/api/mapping/decisions", json=payload)
    assert response.status_code == 422
    assert "keine eigene Ziel-ID" in response.json()["detail"]
    # ID == Kandidat ist widerspruchsfrei und wird angenommen.
    payload["canonical_id"] = "15"
    response = client.post("/api/mapping/decisions", json=payload)
    assert response.status_code == 200
    assert response.json()["data"]["canonical_id"] == "15"


def test_decision_manual_out_of_range_target_is_422(isolated_data_dir):
    # BIGINT-Ueberlauf ist ein Eingabefehler (422), kein Snapshot-409.
    _make_snapshot(isolated_data_dir)
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "espn",
            "entity_type": "club",
            "source_entity_id": "131",
            "action": "manuell",
            "canonical_id": str(2**63),
        },
    )
    assert response.status_code == 422
    assert "ID-Bereichs" in response.json()["detail"]


def test_decision_unknown_case_is_422_problem_json(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "espn",
            "entity_type": "club",
            "source_entity_id": "999",
            "action": "bestaetigt",
        },
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert "Unbekannter Fall" in response.json()["detail"]


def test_decision_manual_invalid_target_is_422(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "espn",
            "entity_type": "club",
            "source_entity_id": "131",
            "action": "manuell",
            "canonical_id": "424242",
        },
    )
    assert response.status_code == 422
    assert "Ungültige Ziel-ID" in response.json()["detail"]


def test_decision_manual_valid_target_saves(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "espn",
            "entity_type": "club",
            "source_entity_id": "131",
            "action": "manuell",
            "canonical_id": "27",
        },
    )
    assert response.status_code == 200
    assert response.json()["data"]["canonical_id"] == "27"


def test_decision_reject_with_target_is_422(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "espn",
            "entity_type": "club",
            "source_entity_id": "131",
            "action": "abgelehnt",
            "canonical_id": "15",
        },
    )
    assert response.status_code == 422
    assert "keine Ziel-ID" in response.json()["detail"]


def test_decision_without_snapshot_is_409():
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "espn",
            "entity_type": "club",
            "source_entity_id": "131",
            "action": "bestaetigt",
        },
    )
    assert response.status_code == 409
    assert "Kein Snapshot aktiv" in response.json()["detail"]


def test_double_decision_latest_wins_both_in_audit(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    payload = {
        "source": "espn",
        "entity_type": "club",
        "source_entity_id": "131",
        "action": "bestaetigt",
    }
    assert client.post("/api/mapping/decisions", json=payload).status_code == 200
    payload["action"] = "abgelehnt"
    assert client.post("/api/mapping/decisions", json=payload).status_code == 200
    store = connect_for_api(isolated_data_dir)
    try:
        rows = all_decisions(store)
    finally:
        store.close()
    assert [d.action for d in rows] == ["bestaetigt", "abgelehnt"]
    # Overlay: der Fall bleibt entschieden (juengste gewinnt), Queue ohne ihn.
    queue = client.get("/api/mapping/queue").json()["data"]
    assert all(c["source_entity_id"] != "131" for c in queue["cases"])


def test_report_without_snapshot_is_defined_null():
    response = client.get("/api/mapping/report")
    assert response.status_code == 200
    assert response.json()["data"] is None


def test_report_sample_pending_then_fehlmatch_quote(isolated_data_dir):
    _make_snapshot(isolated_data_dir)
    report = client.get("/api/mapping/report").json()["data"]
    assert report["entschieden_gesamt"] == 0
    assert report["vermerk"] is None
    reep_sample = next(
        s for s in report["samples"] if s["source_pair"] == "reep-transfermarkt"
    )
    assert reep_sample["status_text"] == "Prüfung ausstehend"
    assert reep_sample["fehlmatch_quote"] is None
    assert reep_sample["drawn_at_utc"] == CUTOFF

    # Stichproben-Fall ablehnen = Fehlmatch (zaehlt in die Quote).
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "reep",
            "entity_type": "player",
            "source_entity_id": "reep_p1",
            "action": "abgelehnt",
        },
    )
    assert response.status_code == 200
    report = client.get("/api/mapping/report").json()["data"]
    assert report["entschieden_gesamt"] == 1
    assert "greifen ab dem nächsten Build" in report["vermerk"]
    reep_sample = next(
        s for s in report["samples"] if s["source_pair"] == "reep-transfermarkt"
    )
    assert reep_sample["geprueft"] == 1
    assert reep_sample["fehlmatch"] == 1
    assert reep_sample["fehlmatch_quote"] == 1.0
    reep_row = next(
        r
        for r in report["rows"]
        if r["source_pair"] == "reep-transfermarkt" and r["entity_type"] == "player"
    )
    assert reep_row["entschieden"] == 1
    assert reep_row["entity_type_label"] == "Spieler"


def test_manual_decision_on_candidate_counts_as_confirmation(isolated_data_dir):
    # Manuell mit ID == Kandidat ist inhaltlich eine Bestätigung: die
    # Fehlmatch-Quote der Stichprobe bleibt 0.
    _make_snapshot(isolated_data_dir)
    response = client.post(
        "/api/mapping/decisions",
        json={
            "source": "reep",
            "entity_type": "player",
            "source_entity_id": "reep_p1",
            "action": "manuell",
            "canonical_id": "10",  # == Kandidat des Stichproben-Falls
        },
    )
    assert response.status_code == 200
    report = client.get("/api/mapping/report").json()["data"]
    reep_sample = next(
        s for s in report["samples"] if s["source_pair"] == "reep-transfermarkt"
    )
    assert reep_sample["geprueft"] == 1
    assert reep_sample["fehlmatch"] == 0
    assert reep_sample["fehlmatch_quote"] == 0.0


def test_sample_size_zero_reports_defined_empty_status(isolated_data_dir):
    snap_dir = _make_snapshot(isolated_data_dir)
    con = duckdb.connect(str(snap_dir / "squadvector.duckdb"))
    try:
        con.execute(
            "INSERT INTO meta.mapping_sample VALUES "
            "('leer-transfermarkt', 0, 50, 0, '" + CUTOFF + "')"
        )
    finally:
        con.close()
    report = client.get("/api/mapping/report").json()["data"]
    sample = next(
        s for s in report["samples"] if s["source_pair"] == "leer-transfermarkt"
    )
    assert sample["status_text"] == "Keine Auto-Matches zu prüfen"
    assert sample["fehlmatch_quote"] is None


def test_lifespan_creates_userstore(isolated_data_dir):
    with TestClient(app):
        pass
    assert (isolated_data_dir / "app.db").is_file()
