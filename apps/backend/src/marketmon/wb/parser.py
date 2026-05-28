"""Извлечение артикула WB из текста (URL или просто число)."""

import re

# Ищем URL товара WB прямо в тексте — Telegram-share из WB кладёт ссылку
# после названия и артикула в скобках, например:
#   "Наушники FreeClip (55038690) Huawei https://www.wildberries.ru/catalog/783682786/detail.aspx?size=..."
# Нужное число — то, что в URL после /catalog/.
_WB_URL_RE = re.compile(
    r"https?://(?:www\.|m\.)?wildberries\.ru/catalog/(\d+)",
    re.IGNORECASE,
)
_PURE_ARTICLE_RE = re.compile(r"^\d{4,12}$")
_ONLY_DIGITS_AND_SEPARATORS_RE = re.compile(r"^[\d\s#№-]+$")


def extract_article_from_input(text: str) -> int | None:
    """Разобрать пользовательский ввод и вернуть артикул WB.

    Принимает:
    - чистый артикул («153631736»),
    - ссылку на товар WB,
    - произвольный текст с WB-ссылкой внутри (как делает share из приложения WB).

    Возвращает None, если ничего узнаваемого не нашлось.
    """
    if not text:
        return None

    text = text.strip()

    # Чистый артикул целиком
    if _PURE_ARTICLE_RE.match(text):
        return int(text)

    # URL может быть где угодно в тексте — ищем по regex
    match = _WB_URL_RE.search(text)
    if match:
        return int(match.group(1))

    # Хост без схемы (на случай "wildberries.ru/catalog/123/..." без http)
    no_scheme_match = re.search(
        r"(?:^|\s)(?:www\.|m\.)?wildberries\.ru/catalog/(\d+)",
        text,
        re.IGNORECASE,
    )
    if no_scheme_match:
        return int(no_scheme_match.group(1))

    return None


def should_explain_unrecognized_product_input(text: str) -> bool:
    """Нужно ли отвечать подсказкой на текст, который не распарсился как товар.

    Обычный человеческий текст лучше молча игнорировать: иначе бот выглядит как
    навязчивый автоответчик. Подсказку даём только если пользователь явно пытался
    прислать ссылку/артикул, но формат не подошёл.
    """
    if not text or not text.strip():
        return False

    normalized = text.strip().lower()
    if "wildberries.ru" in normalized or "wb.ru" in normalized:
        return True
    if normalized.startswith(("http://", "https://", "www.", "m.")):
        return True
    if _ONLY_DIGITS_AND_SEPARATORS_RE.match(normalized) and any(ch.isdigit() for ch in normalized):
        return True
    return False
