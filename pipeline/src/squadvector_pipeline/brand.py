"""Sichtbare Brand-Strings der Pipeline aus dem zentralen Produktvertrag."""

from squadvector_core import PRODUCT_NAME

PIPELINE_DESCRIPTION = f"{PRODUCT_NAME} Daten-Pipeline."
PIPELINE_USER_AGENT = f"{PRODUCT_NAME}-Pipeline"
INVENTORY_USER_AGENT = f"{PRODUCT_NAME}-Inventur"
BROWSER_INVENTORY_USER_AGENT = (
    f"Mozilla/5.0 (X11; Linux x86_64) {INVENTORY_USER_AGENT}"
)

__all__ = [
    "BROWSER_INVENTORY_USER_AGENT",
    "INVENTORY_USER_AGENT",
    "PIPELINE_DESCRIPTION",
    "PIPELINE_USER_AGENT",
]
