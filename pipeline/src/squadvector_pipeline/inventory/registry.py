"""Source registry: name -> adapter for the 12 catalog sources (plain dict)."""

from __future__ import annotations

import logging

import yaml

from squadvector_core.config import get_configs_dir

from .adapters.base import InventoryError, SoccerdataAdapter, SourceAdapter
from .adapters.clubelo import ClubEloAdapter
from .adapters.ergaenzung import ErgaenzungAdapter
from .adapters.reep import ReepAdapter
from .adapters.soccerdata_sources import (
    EspnAdapter,
    FBrefAdapter,
    MatchHistoryAdapter,
    SofascoreAdapter,
    SoFifaAdapter,
    UnderstatAdapter,
    WhoScoredAdapter,
)
from .adapters.statsbomb import StatsBombAdapter
from .adapters.transfermarkt import TransfermarktAdapter

log = logging.getLogger("squadvector.inventory")

ADAPTER_CLASSES: dict[str, type[SourceAdapter]] = {
    "clubelo": ClubEloAdapter,
    "espn": EspnAdapter,
    "fbref": FBrefAdapter,
    "understat": UnderstatAdapter,
    "sofascore": SofascoreAdapter,
    "whoscored": WhoScoredAdapter,
    "sofifa": SoFifaAdapter,
    "matchhistory": MatchHistoryAdapter,
    "statsbomb": StatsBombAdapter,
    "transfermarkt": TransfermarktAdapter,
    "reep": ReepAdapter,
    "ergaenzung": ErgaenzungAdapter,
}


def load_inventory_config() -> dict:
    path = get_configs_dir() / "inventory.yaml"
    with path.open(encoding="utf-8") as handle:
        config = yaml.safe_load(handle)
    if config is None:
        log.warning("inventory.yaml ist leer (%s), es sind keine Quellen konfiguriert.", path)
        return {}
    return config


def build_registry(config: dict) -> dict[str, SourceAdapter]:
    budgets = config.get("budgets", {}) or {}
    registry: dict[str, SourceAdapter] = {}
    for name, source_cfg in (config.get("sources", {}) or {}).items():
        adapter_cls = ADAPTER_CLASSES.get(name)
        if adapter_cls is None:
            raise KeyError(f"Kein Adapter fuer Quelle '{name}' registriert.")
        adapter = adapter_cls(name, source_cfg)
        if isinstance(adapter, SoccerdataAdapter) and not adapter.reader_class:
            raise InventoryError(
                f"Quelle '{name}': reader_class fehlt in configs/inventory.yaml "
                "(Pflicht fuer soccerdata-Quellen)."
            )
        if adapter.budget_key and adapter.budget_key not in budgets:
            raise InventoryError(
                f"Quelle '{name}' deklariert Budget-Key '{adapter.budget_key}', der im "
                "budgets-Block von configs/inventory.yaml fehlt."
            )
        registry[name] = adapter
    return registry
