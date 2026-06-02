from dataclasses import dataclass
from typing import Any

import pytest

from marketmon.ozon import OzonShortLinkResolver, OzonShortLinkUnavailableError


@dataclass
class StubResponse:
    status_code: int
    headers: dict[str, str]


class StubSession:
    def __init__(self, response: StubResponse | None = None) -> None:
        self.response = response
        self.requests: list[tuple[str, dict[str, Any]]] = []

    async def get(self, url: str, **kwargs: Any) -> StubResponse:
        self.requests.append((url, kwargs))
        if self.response is None:
            raise AssertionError("resolver must not request arbitrary URLs")
        return self.response

    async def close(self) -> None:
        pass


async def test_resolve_short_share_url_uses_location_sku_and_mobile_title() -> None:
    session = StubSession(
        StubResponse(
            301,
            headers={
                "Location": (
                    "https://www.ozon.ru/product/parfyumirovannyy-gel-dlya-dusha-"
                    "synergetic-selected-2-sht-1865896131/?from=share_android"
                )
            },
        )
    )

    async with OzonShortLinkResolver(session=session) as resolver:
        ref = await resolver.resolve(
            "Парфюмированный гель для душа SYNERGETIC SELECTED, 2 шт.\nhttps://ozon.ru/t/5UFK8Pg"
        )

    assert session.requests == [
        ("https://ozon.ru/t/5UFK8Pg", {"allow_redirects": False, "timeout": 10.0})
    ]
    assert ref is not None
    assert ref.external_id == "1865896131"
    assert ref.canonical_url == "https://www.ozon.ru/product/1865896131/"
    assert ref.name_hint == "Парфюмированный гель для душа SYNERGETIC SELECTED, 2 шт."


async def test_resolve_short_url_without_share_title_uses_redirect_slug() -> None:
    session = StubSession(
        StubResponse(
            301,
            headers={"Location": "https://www.ozon.ru/product/testovyy-tovar-1865896131/"},
        )
    )

    async with OzonShortLinkResolver(session=session) as resolver:
        ref = await resolver.resolve("https://ozon.ru/t/5UFK8Pg")

    assert ref is not None
    assert ref.name_hint == "Testovyy tovar"


async def test_resolve_short_url_rejects_non_product_location() -> None:
    session = StubSession(
        StubResponse(301, headers={"Location": "https://example.com/product/123/"})
    )

    async with OzonShortLinkResolver(session=session) as resolver:
        with pytest.raises(OzonShortLinkUnavailableError):
            await resolver.resolve("https://ozon.ru/t/5UFK8Pg")


async def test_resolve_ignores_text_without_ozon_short_url() -> None:
    session = StubSession()

    async with OzonShortLinkResolver(session=session) as resolver:
        assert await resolver.resolve("https://example.com/product/123/") is None

    assert session.requests == []
