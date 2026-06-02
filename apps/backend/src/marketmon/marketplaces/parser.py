"""Recognize supported marketplace product references in user input."""

import re
from dataclasses import dataclass
from typing import Literal

from marketmon.wb.parser import extract_article_from_input

Marketplace = Literal["wildberries", "ozon"]

_OZON_PRODUCT_URL_RE = re.compile(
    r"https?://(?:www\.)?ozon\.ru/product/(?:(?P<slug>[^/?#]*)-)?(?P<sku>\d+)(?:[/?#]|$)",
    re.IGNORECASE,
)
_OZON_PRODUCT_URL_NO_SCHEME_RE = re.compile(
    r"(?:^|\s)(?:www\.)?ozon\.ru/product/(?:(?P<slug>[^/?#]*)-)?(?P<sku>\d+)(?:[/?#]|$)",
    re.IGNORECASE,
)
_OZON_SHORT_URL_RE = re.compile(
    r"https?://(?:www\.)?ozon\.ru/t/[A-Za-z0-9_-]+(?:[/?#][^\s]*)?",
    re.IGNORECASE,
)
_ONLY_DIGITS_AND_SEPARATORS_RE = re.compile(r"^[\d\s#№-]+$")


@dataclass(frozen=True, slots=True)
class ProductRef:
    marketplace: Marketplace
    external_id: str
    canonical_url: str
    name_hint: str | None = None


def _name_hint_before_url(text: str, url_start: int) -> str | None:
    """Use the title line included by mobile marketplace share sheets."""
    prefix = text[:url_start]
    if "\n" not in prefix:
        return None
    title = prefix.rstrip().rsplit("\n", maxsplit=1)[-1].strip()
    return title or None


def _name_hint_from_slug(slug: str | None) -> str | None:
    if not slug:
        return None
    name = " ".join(slug.split("-")).strip()
    return name[:1].upper() + name[1:] if name else None


def _ozon_ref_from_match(text: str, match: re.Match[str]) -> ProductRef:
    external_id = match.group("sku")
    return ProductRef(
        marketplace="ozon",
        external_id=external_id,
        canonical_url=f"https://www.ozon.ru/product/{external_id}/",
        name_hint=_name_hint_before_url(text, match.start())
        or _name_hint_from_slug(match.group("slug")),
    )


def extract_product_ref_from_input(text: str) -> ProductRef | None:
    """Parse a WB article/link or an Ozon long product URL.

    Pure numeric input intentionally stays WB-compatible. Ozon IDs are accepted
    only inside Ozon URLs because a bare number does not identify a marketplace.
    """
    if not text:
        return None

    ozon_match = _OZON_PRODUCT_URL_RE.search(text) or _OZON_PRODUCT_URL_NO_SCHEME_RE.search(text)
    if ozon_match:
        return _ozon_ref_from_match(text, ozon_match)

    article = extract_article_from_input(text)
    if article is None:
        return None
    return ProductRef(
        marketplace="wildberries",
        external_id=str(article),
        canonical_url=f"https://www.wildberries.ru/catalog/{article}/detail.aspx",
    )


def extract_ozon_short_url(text: str) -> str | None:
    """Return a recognized Ozon share URL. Resolution deliberately stays async."""
    if not text:
        return None
    match = _OZON_SHORT_URL_RE.search(text)
    return match.group(0) if match else None


def extract_name_hint_before_url(text: str, url: str) -> str | None:
    """Extract the product title emitted by the mobile share sheet."""
    url_start = text.find(url)
    if url_start < 0:
        return None
    return _name_hint_before_url(text, url_start)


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
