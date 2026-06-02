"""Marketplace-neutral input parser tests."""

import pytest

from marketmon.marketplaces import extract_product_ref_from_input


@pytest.mark.parametrize(
    ("text", "marketplace", "external_id"),
    [
        ("153631736", "wildberries", "153631736"),
        (
            "https://www.wildberries.ru/catalog/153631736/detail.aspx",
            "wildberries",
            "153631736",
        ),
        (
            "Смотри https://www.ozon.ru/product/kofe-v-zernah-1234567890/?oos_search=false",
            "ozon",
            "1234567890",
        ),
        ("https://ozon.ru/product/1234567890/", "ozon", "1234567890"),
        ("ozon.ru/product/test-987654321/", "ozon", "987654321"),
    ],
)
def test_extract_product_ref(text: str, marketplace: str, external_id: str) -> None:
    ref = extract_product_ref_from_input(text)
    assert ref is not None
    assert ref.marketplace == marketplace
    assert ref.external_id == external_id


def test_ozon_short_link_is_not_guessed() -> None:
    assert extract_product_ref_from_input("https://ozon.ru/t/example") is None


def test_ozon_long_url_uses_readable_slug_name_hint() -> None:
    ref = extract_product_ref_from_input(
        "https://www.ozon.ru/product/drip-kofe-tasty-coffee-kolumbiya-dekaf-"
        "10-sht-po-11-5-g-795778588/?at=x"
    )

    assert ref is not None
    assert ref.external_id == "795778588"
    assert ref.name_hint == "Drip kofe tasty coffee kolumbiya dekaf 10 sht po 11 5 g"


def test_ozon_share_title_before_long_url_wins_over_slug() -> None:
    ref = extract_product_ref_from_input(
        "Точное название товара\nhttps://www.ozon.ru/product/translit-name-795778588/"
    )

    assert ref is not None
    assert ref.name_hint == "Точное название товара"
