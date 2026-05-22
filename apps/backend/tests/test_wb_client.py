"""Тесты парсинга ответа card.wb.ru (v4 формат)."""

from marketmon.wb.client import WBClient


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
