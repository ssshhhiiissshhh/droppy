"""Marketplace-neutral product parsing and shared data types."""

from marketmon.marketplaces.parser import (
    ProductRef,
    extract_name_hint_before_url,
    extract_ozon_short_url,
    extract_product_ref_from_input,
    should_explain_unrecognized_product_input,
)

__all__ = [
    "ProductRef",
    "extract_name_hint_before_url",
    "extract_ozon_short_url",
    "extract_product_ref_from_input",
    "should_explain_unrecognized_product_input",
]
