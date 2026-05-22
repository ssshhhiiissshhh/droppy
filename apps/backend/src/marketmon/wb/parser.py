"""Извлечение артикула WB из текста (URL или просто число)."""

import re
from urllib.parse import urlparse

# Поддерживаем все варианты которые видели:
# https://www.wildberries.ru/catalog/<article>/detail.aspx
# https://wildberries.ru/catalog/<article>/detail.aspx
# https://www.wildberries.ru/catalog/<article>/...
# Мобильное приложение шарит как https://www.wildberries.ru/catalog/<article>?...
_WB_HOSTS = {"wildberries.ru", "www.wildberries.ru", "m.wildberries.ru"}
_ARTICLE_FROM_PATH_RE = re.compile(r"/catalog/(\d+)(?:/|$|\?)")
_PURE_ARTICLE_RE = re.compile(r"^\d{4,12}$")


def extract_article_from_input(text: str) -> int | None:
    """Разобрать пользовательский ввод и вернуть артикул WB.

    Принимает либо чистый артикул («153631736»), либо ссылку на товар WB.
    Возвращает None, если ничего узнаваемого не нашлось.
    """
    if not text:
        return None

    text = text.strip()

    # Чистый артикул
    if _PURE_ARTICLE_RE.match(text):
        return int(text)

    # URL
    try:
        url = text if text.startswith("http") else f"https://{text}"
        parsed = urlparse(url)
        host = parsed.hostname or ""
        if host.lower() not in _WB_HOSTS:
            return None
        match = _ARTICLE_FROM_PATH_RE.search(parsed.path)
        if match:
            return int(match.group(1))
    except (ValueError, AttributeError):
        return None

    return None
