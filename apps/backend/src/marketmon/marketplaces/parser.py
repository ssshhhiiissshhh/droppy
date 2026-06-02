"""Recognize supported marketplace product references in user input."""

import re
from dataclasses import dataclass
from typing import Literal

from marketmon.wb.parser import extract_article_from_input

Marketplace = Literal["wildberries", "ozon"]

_OZON_PRODUCT_URL_RE = re.compile(
    r"https?://(?:www\.)?ozon\.ru/product/(?:[^/?#]*-)?(\d+)(?:[/?#]|$)",
    re.IGNORECASE,
)
_OZON_PRODUCT_URL_NO_SCHEME_RE = re.compile(
    r"(?:^|\s)(?:www\.)?ozon\.ru/product/(?:[^/?#]*-)?(\d+)(?:[/?#]|$)",
    re.IGNORECASE,
)
_ONLY_DIGITS_AND_SEPARATORS_RE = re.compile(r"^[\d\s#№-]+$")


@dataclass(frozen=True, slots=True)
class ProductRef:
    marketplace: Marketplace
    external_id: str
    canonical_url: str


def extract_product_ref_from_input(text: str) -> ProductRef | None:
    """Parse a WB article/link or an Ozon long product URL.

    Pure numeric input intentionally stays WB-compatible. Ozon IDs are accepted
    only inside Ozon URLs because a bare number does not identify a marketplace.
    """
    if not text:
        return None

    ozon_match = _OZON_PRODUCT_URL_RE.search(text) or _OZON_PRODUCT_URL_NO_SCHEME_RE.search(text)
    if ozon_match:
        external_id = ozon_match.group(1)
        return ProductRef(
            marketplace="ozon",
            external_id=external_id,
            canonical_url=f"https://www.ozon.ru/product/{external_id}/",
        )

    article = extract_article_from_input(text)
    if article is None:
        return None
    return ProductRef(
        marketplace="wildberries",
        external_id=str(article),
        canonical_url=f"https://www.wildberries.ru/catalog/{article}/detail.aspx",
    )


def should_explain_unrecognized_product_input(text: str) -> bool:
    """Whether a failed parse looks like an attempted marketplace product input."""
    if not text or not text.strip():
        return False

    normalized = text.strip().lower()
    if any(host in normalized for host in ("wildberries.ru", "wb.ru", "ozon.ru")):
        return True
    if normalized.startswith(("http://", "https://", "www.", "m.")):
        return True
    return bool(
        _ONLY_DIGITS_AND_SEPARATORS_RE.match(normalized) and any(ch.isdigit() for ch in normalized)
    )
