import json

import pytest

from squadvector_core.schema import (
    MIN_SUPPORTED_SCHEMA_VERSION,
    SNAPSHOT_SCHEMA_VERSION,
    ManifestError,
    PointerError,
    SchemaVersionMismatchError,
    ensure_supported_schema,
    load_manifest,
    parse_manifest,
    read_pointer,
)


def _valid_manifest() -> dict:
    return {
        "snapshot_id": "0001_20260712",
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "cutoff_utc": "2026-07-12T03:00:00+00:00",
        "sources": [{"source": "clubelo", "cutoff_utc": "2026-07-12T00:44:14+00:00"}],
        "coverage": {"rows": 1200},
        "parameters": {"coverage": {"voll": 0.9, "teilweise": 0.3}},
    }


def test_parse_manifest_accepts_valid_data():
    manifest = parse_manifest(_valid_manifest())
    assert manifest.snapshot_id == "0001_20260712"
    assert manifest.schema_version == SNAPSHOT_SCHEMA_VERSION
    assert manifest.cutoff_utc == "2026-07-12T03:00:00+00:00"


@pytest.mark.parametrize(
    "missing",
    ["snapshot_id", "schema_version", "cutoff_utc", "sources", "coverage", "parameters"],
)
def test_parse_manifest_rejects_missing_required_field(missing):
    data = _valid_manifest()
    del data[missing]
    with pytest.raises(ManifestError, match=missing):
        parse_manifest(data)


def test_parse_manifest_rejects_non_utc_cutoff():
    data = _valid_manifest()
    data["cutoff_utc"] = "2026-07-12T03:00:00+02:00"
    with pytest.raises(ManifestError, match="UTC"):
        parse_manifest(data)


def test_parse_manifest_rejects_unparseable_cutoff():
    data = _valid_manifest()
    data["cutoff_utc"] = "12.07.2026"
    with pytest.raises(ManifestError, match="ISO-8601"):
        parse_manifest(data)


def test_parse_manifest_rejects_source_without_cutoff_field():
    data = _valid_manifest()
    data["sources"] = [{"source": "clubelo"}]
    with pytest.raises(ManifestError, match="cutoff_utc"):
        parse_manifest(data)


def test_parse_manifest_allows_null_source_cutoff():
    data = _valid_manifest()
    data["sources"] = [{"source": "clubelo", "cutoff_utc": None}]
    parse_manifest(data)


def test_parse_manifest_dq_is_optional_for_pre_1_5_snapshots():
    # Seed-Kopien von vor Story 1.5 tragen kein dq-Feld und bleiben gueltig.
    assert parse_manifest(_valid_manifest()).dq is None
    data = _valid_manifest()
    data["dq"] = {"gate": "bestanden", "findings": {"kritisch": 0, "unkritisch": 0}}
    assert parse_manifest(data).dq["gate"] == "bestanden"


def test_parse_manifest_rejects_non_object_dq():
    data = _valid_manifest()
    data["dq"] = "bestanden"
    with pytest.raises(ManifestError, match="'dq'"):
        parse_manifest(data)


@pytest.mark.parametrize(
    "bad", ["2026-07-12T00:44:14+02:00", "2026-07-12T00:44:14", "12.07.2026", 42]
)
def test_parse_manifest_rejects_non_utc_source_cutoff(bad):
    """P11: Quellen-Stichtage durchlaufen dieselbe UTC-Pruefung wie der globale."""
    data = _valid_manifest()
    data["sources"] = [{"source": "clubelo", "cutoff_utc": bad}]
    with pytest.raises(ManifestError):
        parse_manifest(data)


def test_ensure_supported_schema_rejects_mismatch_with_german_message():
    data = _valid_manifest()
    data["schema_version"] = 99
    manifest = parse_manifest(data)
    with pytest.raises(SchemaVersionMismatchError, match="Schema-Version 99"):
        ensure_supported_schema(manifest)


def test_schema_mismatch_message_depends_on_direction():
    """P11: zu neuer Snapshot -> App aktualisieren, zu alter -> neu bauen."""
    newer = _valid_manifest()
    newer["schema_version"] = SNAPSHOT_SCHEMA_VERSION + 1
    with pytest.raises(SchemaVersionMismatchError, match="App-Version aktualisieren"):
        ensure_supported_schema(parse_manifest(newer))
    older = _valid_manifest()
    older["schema_version"] = MIN_SUPPORTED_SCHEMA_VERSION - 1
    with pytest.raises(SchemaVersionMismatchError, match="neu bauen"):
        ensure_supported_schema(parse_manifest(older))


def test_ensure_supported_schema_accepts_current_version():
    ensure_supported_schema(parse_manifest(_valid_manifest()))


def test_ensure_supported_schema_accepts_min_supported_version():
    """Story 10.2: ein Alt-Snapshot im kompatiblen Bereich (Version 1, ohne die
    neuen Tabellen) bleibt bedienbar — nicht verweigert, nur mit Absenz."""
    data = _valid_manifest()
    data["schema_version"] = MIN_SUPPORTED_SCHEMA_VERSION
    ensure_supported_schema(parse_manifest(data))


def test_load_manifest_missing_file_raises_german_error(tmp_path):
    with pytest.raises(ManifestError, match="fehlt"):
        load_manifest(tmp_path)


def test_load_manifest_invalid_json_raises_german_error(tmp_path):
    (tmp_path / "manifest.json").write_text("{kaputt", encoding="utf-8")
    with pytest.raises(ManifestError, match="JSON"):
        load_manifest(tmp_path)


def test_read_pointer_returns_none_when_missing(tmp_path):
    assert read_pointer(tmp_path / "active.json") is None


def test_read_pointer_returns_version(tmp_path):
    pointer = tmp_path / "active.json"
    pointer.write_text(json.dumps({"version": "0001_20260712"}), encoding="utf-8")
    assert read_pointer(pointer) == "0001_20260712"


def test_read_pointer_rejects_malformed_content(tmp_path):
    pointer = tmp_path / "active.json"
    pointer.write_text("{}", encoding="utf-8")
    with pytest.raises(PointerError, match="version"):
        read_pointer(pointer)
