"""Тесты разбора start_param для рефералов и шеринга товаров."""

import pytest

from marketmon.services.referrals import parse_start_param


@pytest.mark.parametrize(
    "input,expected",
    [
        # Чистый referral
        ("ref_123456", {"article": None, "referrer_id": 123456}),
        # Шеринг товара
        ("p_153631736", {"article": 153631736, "referrer_id": None}),
        # Шеринг товара с рефом
        ("p_153631736_ref_42", {"article": 153631736, "referrer_id": 42}),
        # Пустой/мусор
        (None, {"article": None, "referrer_id": None}),
        ("", {"article": None, "referrer_id": None}),
        ("garbage", {"article": None, "referrer_id": None}),
    ],
)
def test_parse_start_param(input: str | None, expected: dict) -> None:
    assert parse_start_param(input) == expected
