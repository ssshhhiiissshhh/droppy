"""Resolve Ozon's public mobile share redirects without fetching product pages."""

from typing import Any, Protocol

from curl_cffi import requests
from curl_cffi.requests import AsyncSession

from marketmon.marketplaces import (
    ProductRef,
    extract_name_hint_before_url,
    extract_ozon_short_url,
    extract_product_ref_from_input,
)


class OzonShortLinkUnavailableError(RuntimeError):
    """Ozon's public short-link endpoint could not be resolved."""


class _AsyncGetSession(Protocol):
    async def get(self, url: str, **kwargs: Any) -> Any: ...

    async def close(self) -> None: ...


class OzonShortLinkResolver:
    """Resolve a strict `ozon.ru/t/...` URL through one public redirect response."""

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        session: _AsyncGetSession | None = None,
    ):
        self._timeout = timeout
        self._session = session or AsyncSession(
            headers={
                "Accept": "text/html,application/xhtml+xml",
                "User-Agent": "Droppy/1.0 (+https://droppy-chi.vercel.app)",
            },
        )
        self._owns_session = session is None

    async def close(self) -> None:
        if self._owns_session:
            await self._session.close()

    async def __aenter__(self) -> "OzonShortLinkResolver":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    async def resolve(self, text: str) -> ProductRef | None:
        short_url = extract_ozon_short_url(text)
        if short_url is None:
            return None

        try:
            response = await self._session.get(
                short_url,
                allow_redirects=False,
                timeout=self._timeout,
            )
        except requests.RequestsError as exc:
            raise OzonShortLinkUnavailableError("Ozon short link request failed") from exc
        if response.status_code >= 400:
            raise OzonShortLinkUnavailableError(
                f"Ozon short link returned HTTP {response.status_code}"
            )

        location = response.headers.get("Location")
        if not location:
            raise OzonShortLinkUnavailableError("Ozon short link response has no Location")

        ref = extract_product_ref_from_input(location)
        if ref is None or ref.marketplace != "ozon":
            raise OzonShortLinkUnavailableError("Ozon short link target is not a product URL")

        return ProductRef(
            marketplace=ref.marketplace,
            external_id=ref.external_id,
            canonical_url=ref.canonical_url,
            name_hint=extract_name_hint_before_url(text, short_url) or ref.name_hint,
        )
