"""Pytest-Fixtures der Pipeline-Tests.

Die importierbaren Helfer (domain_yaml, seed_mapping_raw, ...) leben in
``snapshot_fixtures.py``: das Modul "conftest" ist im Gesamtlauf
(core/ pipeline/ api/) nicht eindeutig — api/tests traegt ein eigenes
conftest, `from conftest import ...` loeste je nach sys.path-Reihenfolge
auf das falsche.
"""

import urllib.request

import pytest


@pytest.fixture
def no_network(monkeypatch):
    """Netzfrei-Guard: jeder urlopen-Versuch im Test ist ein Fehler."""

    def _boom(*args, **kwargs):
        raise AssertionError("Test hat versucht, das Netz zu erreichen")

    monkeypatch.setattr(urllib.request, "urlopen", _boom)
