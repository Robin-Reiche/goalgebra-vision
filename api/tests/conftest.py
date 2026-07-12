import pytest

from squadvector_api import main, snapshot


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Hermetische Tests: nie gegen das echte DATA_DIR des Entwicklers lesen."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    snapshot.reset_cache()
    # Test-Snapshots teilen sich dieselbe snapshot_id mit unterschiedlichem
    # Inhalt — das Verfuegbar-Memo darf nie in den naechsten Test lecken.
    main._LINEUPS_VERFUEGBAR_MEMO.clear()
    yield data_dir
    snapshot.reset_cache()
    main._LINEUPS_VERFUEGBAR_MEMO.clear()
