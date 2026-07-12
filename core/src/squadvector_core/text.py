"""Namens-Normalisierung fuer Fuzzy-Matching und (spaeter) den Suchindex (AD-5).

Lebt in core, damit Mapping-Engine (Story 1.6) und Suchindex (Epic 2)
identisch normalisieren: casefold, Diakritika-Fold (NFD, combining marks
strippen), Sonderzeichen zu Leerzeichen, Whitespace kollabieren.
"""

from __future__ import annotations

import unicodedata


def normalize_name(value: str | None) -> str:
    """'FC Bayern München' -> 'fc bayern munchen'; None/leer -> ''."""
    if not value:
        return ""
    decomposed = unicodedata.normalize("NFD", value.casefold())
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    cleaned = "".join(c if c.isalnum() else " " for c in stripped)
    return " ".join(cleaned.split())
