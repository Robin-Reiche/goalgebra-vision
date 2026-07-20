"""Tests fuer die Lizenz-Allowlist (Story 8.2, AC-1, NFR-7): der Loader
gegen die echte configs/modell-lizenzen.yaml und die Pruefung, die ein
Modell-Artefakt ohne oder mit verbotener Lizenz nicht ins Manifest laesst."""

import pytest

from squadvector_core import lizenzen


def _write_allowlist(tmp_path, monkeypatch, content: str) -> None:
    cfg = tmp_path / "configs"
    cfg.mkdir(exist_ok=True)
    (cfg / lizenzen.LIZENZEN_FILENAME).write_text(content, encoding="utf-8")
    monkeypatch.setenv("CONFIGS_DIR", str(cfg))


def test_repo_allowlist_loads_and_carries_both_sections():
    allowlist = lizenzen.load_lizenz_allowlist()
    assert "Apache-2.0" in allowlist.erlaubt
    assert "AGPL-3.0-only" in allowlist.verboten
    assert allowlist.verboten["AGPL-3.0-only"]


def test_pruefe_lizenz_accepts_allowed():
    assert lizenzen.pruefe_lizenz("Apache-2.0") is None


def test_pruefe_lizenz_rejects_agpl_with_reason():
    """Die Meldung nennt den hinterlegten Grund, nicht nur die Kennung."""
    with pytest.raises(lizenzen.LizenzError, match="Netzwerk-Copyleft") as exc:
        lizenzen.pruefe_lizenz("AGPL-3.0-only")
    assert "AGPL-3.0-only" in str(exc.value)


@pytest.mark.parametrize("spdx", ["", "   ", "Erfundene-1.0"])
def test_pruefe_lizenz_rejects_missing_and_unknown(spdx):
    with pytest.raises(lizenzen.LizenzError):
        lizenzen.pruefe_lizenz(spdx)


def test_missing_file_is_lizenz_error(tmp_path, monkeypatch):
    monkeypatch.setenv("CONFIGS_DIR", str(tmp_path / "leer"))
    with pytest.raises(lizenzen.LizenzError, match="fehlt oder ist nicht lesbar"):
        lizenzen.load_lizenz_allowlist()


def test_verbotene_lizenz_ohne_grund_is_error(tmp_path, monkeypatch):
    _write_allowlist(
        tmp_path,
        monkeypatch,
        "erlaubt:\n  - spdx: MIT\nverboten:\n  - spdx: AGPL-3.0-only\n",
    )
    with pytest.raises(lizenzen.LizenzError, match="Klartext-Grund"):
        lizenzen.load_lizenz_allowlist()


def test_lizenz_in_beiden_listen_is_error(tmp_path, monkeypatch):
    _write_allowlist(
        tmp_path,
        monkeypatch,
        "erlaubt:\n  - spdx: MIT\nverboten:\n  - spdx: MIT\n    grund: nein\n",
    )
    with pytest.raises(lizenzen.LizenzError, match="zugleich"):
        lizenzen.load_lizenz_allowlist()
