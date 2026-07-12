"""Snapshot-Mechanik (AD-2): Build in Staging, atomare Aktivierung, Seed-Import.

Einziger Schreiber von ``data/snapshots/``, ``active.json`` und
``example.json`` ist diese Pipeline (Konvention Daten-Ownership).
"""


class SnapshotError(Exception):
    """Snapshot-level error with a German, actionable message."""
