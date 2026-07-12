import pytest

from squadvector_api import snapshot


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Hermetische Tests: nie gegen das echte DATA_DIR des Entwicklers lesen."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setenv("DATA_DIR", str(data_dir))
    snapshot.reset_cache()
    yield data_dir
    snapshot.reset_cache()
