"""Quellenuebergreifendes ID-Mapping (FR-46, AD-3): Ingest, Engine, Report.

Kanonische IDs sind Transfermarkt-IDs (player_id, club_id, game_id).
Mapping-Reihenfolge bindend: Nutzer-Entscheidungen (Store) > reep
(Mapping-Ressource) > Fuzzy-Fallback mit Schwellen aus configs/domain.yaml.
Unmappbares bleibt unmatched und haengt an keiner Entitaet.
"""

from .run import run_mapping_step

__all__ = ["run_mapping_step"]
