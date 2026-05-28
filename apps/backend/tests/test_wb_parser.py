"""Тесты парсера ссылок/артикулов WB."""

import pytest

from marketmon.wb.parser import (
    extract_article_from_input,
    should_explain_unrecognized_product_input,
)


@pytest.mark.parametrize(
    "text,expected",
    [
        # Чистые артикулы
        ("153631736", 153631736),
        ("  153631736  ", 153631736),
        ("12345", 12345),
        # Полная ссылка
        (
            "https://www.wildberries.ru/catalog/153631736/detail.aspx",
            153631736,
        ),
        # Без www
        ("https://wildberries.ru/catalog/153631736/detail.aspx", 153631736),
        # Мобильная
        ("https://m.wildberries.ru/catalog/153631736/detail.aspx", 153631736),
        # С query string (как из приложения)
        (
            "https://www.wildberries.ru/catalog/153631736/detail.aspx?targetUrl=BP",
            153631736,
        ),
        # Без схемы
        ("www.wildberries.ru/catalog/153631736/detail.aspx", 153631736),
        # Share из WB-приложения: название + артикул в скобках + URL.
        # Артикул в скобках (55038690) НЕ совпадает с nm в URL — берём из URL.
        (
            "Наушники FreeClip 2 голубые (55038690) Huawei "
            "https://www.wildberries.ru/catalog/783682786/detail.aspx?size=1155368541",
            783682786,
        ),
        # Просто URL с лишним текстом до
        (
            "Посмотри: https://www.wildberries.ru/catalog/153631736/detail.aspx крутая штука",
            153631736,
        ),
        # Mobile share
        (
            "Платье https://m.wildberries.ru/catalog/153631736/detail.aspx?targetUrl=BP",
            153631736,
        ),
    ],
)
def test_extracts_article(text: str, expected: int) -> None:
    assert extract_article_from_input(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "  ",
        "hello world",
        "https://ozon.ru/product/123456",
        "https://www.wildberries.ru/about",  # без артикула
        "abc",
        "1",  # слишком короткий артикул
    ],
)
def test_rejects_garbage(text: str) -> None:
    assert extract_article_from_input(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "чувак я просто пишу тебе текст",
        "мне похуй",
        "можешь не присылать мне ничего про него",
        "",
        "  ",
    ],
)
def test_plain_chat_text_does_not_need_product_hint(text: str) -> None:
    assert should_explain_unrecognized_product_input(text) is False


@pytest.mark.parametrize(
    "text",
    [
        "https://www.wildberries.ru/about",
        "https://ozon.ru/product/123456",
        "123 456",
        "№ 123456",
    ],
)
def test_suspicious_product_input_gets_hint(text: str) -> None:
    assert should_explain_unrecognized_product_input(text) is True
