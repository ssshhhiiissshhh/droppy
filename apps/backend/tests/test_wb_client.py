"""Тесты парсинга ответа card.wb.ru (v4 формат)."""

from unittest.mock import patch

import pytest

from marketmon.wb.client import (
    WBClient,
    WBUnavailableError,
    _basket_for_article,
    image_url_for_article,
)


def test_parse_v4_card_with_product_price() -> None:
    """В v4 актуальная цена лежит в sizes[].price.product (в копейках)."""
    raw = {
        "id": 12345678,
        "name": "Тестовый товар",
        "brand": "TestBrand",
        "reviewRating": 4.7,
        "feedbacks": 42,
        "sizes": [
            {
                "name": "M",
                "price": {"basic": 500000, "product": 350000},
                "stocks": [{"qty": 5}],
            }
        ],
    }

    card = WBClient._parse_card(raw)

    assert card.article == 12345678
    assert card.name == "Тестовый товар"
    assert card.brand == "TestBrand"
    assert card.price == 350000  # product, не basic
    assert card.in_stock is True
    assert card.rating == 4.7
    assert card.reviews_count == 42


def test_parse_v4_card_takes_min_price_across_sizes() -> None:
    """Если у размеров разные цены — берём минимальную."""
    raw = {
        "id": 1,
        "name": "X",
        "brand": "Y",
        "sizes": [
            {"price": {"product": 500000}, "stocks": []},
            {"price": {"product": 300000}, "stocks": [{"qty": 1}]},
            {"price": {"product": 400000}, "stocks": []},
        ],
    }

    card = WBClient._parse_card(raw)
    assert card.price == 300000


def test_parse_card_no_stock() -> None:
    """Если ни у одного размера нет qty>0 — товар не в наличии."""
    raw = {
        "id": 1,
        "name": "X",
        "brand": "Y",
        "sizes": [
            {"price": {"product": 100000}, "stocks": []},
            {"price": {"product": 100000}, "stocks": [{"qty": 0}]},
        ],
    }
    card = WBClient._parse_card(raw)
    assert card.in_stock is False


def test_parse_card_no_price_returns_none() -> None:
    """Если у всех размеров нет блока price — price=None (не падаем)."""
    raw = {
        "id": 1,
        "name": "X",
        "brand": None,
        "sizes": [{"stocks": []}],
    }
    card = WBClient._parse_card(raw)
    assert card.price is None
    assert card.brand is None


def test_parse_card_falls_back_to_total_for_old_format() -> None:
    """Если API когда-то отдал старый формат с price.total — тоже работает."""
    raw = {
        "id": 1,
        "name": "Старый формат",
        "brand": "Z",
        "sizes": [{"price": {"total": 250000}, "stocks": [{"qty": 1}]}],
    }
    card = WBClient._parse_card(raw)
    assert card.price == 250000


@pytest.mark.parametrize(
    "article,expected_basket",
    [
        # Ожидания соответствуют табличному маппингу _BASKET_RANGES.
        # find_image_url правит промахи через HEAD-скан соседних баскетов.
        (544988575, 28),  # AirPods Pro 3, vol=5449 → (5501, 28)
        (863134366, 39),  # iPhone 17 Pro, vol=8631 → (8933, 39); WB ответил 38 — для этого fallback
        (12345678, 1),  # vol=123 → (143, 1)
        (100000000, 5),  # vol=1000 → (1007, 5)
        (300000000, 18),  # vol=3000 → (3053, 18)
        (1500000000, 59),  # vol=15000 → (15173, 59)
    ],
)
def test_basket_lookup(article: int, expected_basket: int) -> None:
    _, _, basket = _basket_for_article(article)
    assert basket == expected_basket, (
        f"article {article} → basket {basket}, ожидали {expected_basket}"
    )


def test_basket_extrapolates_for_huge_articles() -> None:
    """За хвостом таблицы — экстраполяция, не падение."""
    _, _, basket = _basket_for_article(9999999999)  # vol=99999
    assert basket >= 60


def test_basket_returns_vol_and_part() -> None:
    """Проверяем что vol и part считаются корректно."""
    vol, part, _ = _basket_for_article(544988575)
    assert vol == 5449
    assert part == 544988


def test_image_url_for_article_uses_basket_path() -> None:
    assert (
        image_url_for_article(544988575)
        == "https://basket-28.wbbasket.ru/vol5449/part544988/544988575/images/c516x688/1.webp"
    )


@pytest.mark.asyncio
async def test_fetch_cards_uses_standard_http_client() -> None:
    payload = {
        "products": [
            {
                "id": 12345678,
                "name": "Тестовый товар",
                "brand": "TestBrand",
                "sizes": [{"price": {"product": 350000}, "stocks": [{"qty": 5}]}],
            }
        ]
    }

    async with WBClient() as wb:
        with patch.object(wb, "_fetch_json_with_urllib", return_value=payload) as fetch:
            cards = await wb.fetch_cards([12345678])

    assert cards[0].price == 350000
    fetch.assert_called_once_with(
        "https://card.wb.ru/cards/v4/detail?appType=1&curr=rub&dest=-1257786&nm=12345678"
    )


@pytest.mark.asyncio
async def test_fetch_cards_wraps_upstream_error() -> None:
    async with WBClient() as wb:
        with (
            patch.object(wb, "_fetch_json_with_urllib", side_effect=OSError("blocked")),
            pytest.raises(WBUnavailableError),
        ):
            await wb.fetch_cards([12345678])
