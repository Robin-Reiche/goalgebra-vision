from squadvector_core import PRODUCT_NAME
from squadvector_pipeline.brand import (
    BROWSER_INVENTORY_USER_AGENT,
    INVENTORY_USER_AGENT,
    PIPELINE_DESCRIPTION,
    PIPELINE_USER_AGENT,
)


def test_pipeline_brand_strings_derive_from_product_name():
    assert PRODUCT_NAME == "Goalgebra"
    assert PIPELINE_DESCRIPTION == "Goalgebra Daten-Pipeline."
    assert PIPELINE_USER_AGENT == "Goalgebra-Pipeline"
    assert INVENTORY_USER_AGENT == "Goalgebra-Inventur"


def test_browser_inventory_user_agent_keeps_existing_prefix():
    assert BROWSER_INVENTORY_USER_AGENT == (
        "Mozilla/5.0 (X11; Linux x86_64) Goalgebra-Inventur"
    )
