"""Ozon buyer-facing price client with storefront probing and ImPrice fallback."""

import asyncio
import json
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Protocol
from urllib.parse import quote

import httpx
import structlog
from curl_cffi import requests as curl_requests
from curl_cffi.requests import AsyncSession

from marketmon.config import settings
from marketmon.outbound import ozon_outbound_gate

logger = structlog.get_logger(__name__)

IMPRICE_JOBS_URL = "https://parser-b.imprice.ru/api/v1/prices/jobs"
OZON_STOREFRONT_URLS = (
    "https://www.ozon.ru/api/entrypoint-api.bx/page/json/v2?url={path}",
    "https://www.ozon.ru/api/composer-api.bx/page/json/v2?url={path}",
    "https://api.ozon.ru/composer-api.bx/page/json/v2?url={path}",
)
OZON_STOREFRONT_HEADERS = {
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/136.0.0.0 Safari/537.36"
    ),
    "X-O3-App-Name": "dweb_client",
}


class OzonUnavailableError(RuntimeError):
    """The configured Ozon price source is unavailable."""


class _AsyncStorefrontSession(Protocol):
    async def get(self, url: str, **kwargs: Any) -> Any: ...

    async def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class OzonPriceInfo:
    """One Ozon SKU snapshot returned by an Ozon price source."""

    sku: str
    price: int | None  # kopecks; Ozon Card price when present.
    in_stock: bool
    title: str | None = None
    image_url: str | None = None
    regular_price: int | None = None
    original_price: int | None = None
    source: str = "imprice"
    price_details: dict[str, Any] | None = None


class OzonClient:
    """Fetch Ozon prices from storefront JSON first, then fall back to ImPrice."""

    def __init__(
        self,
        *,
        cabinet_id: str | None = None,
        api_key: str | None = None,
        timeout: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
        storefront_enabled: bool | None = None,
        storefront_session: _AsyncStorefrontSession | None = None,
    ):
        self._cabinet_id = cabinet_id or settings.imprice_cabinet_id
        configured_api_key = settings.imprice_api_key
        self._api_key = api_key or (
            configured_api_key.get_secret_value() if configured_api_key is not None else None
        )
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)
        self._storefront_enabled = (
            settings.ozon_storefront_enabled if storefront_enabled is None else storefront_enabled
        )
        self._storefront_session = (
            storefront_session
            if storefront_session is not None
            else (
                AsyncSession(headers=OZON_STOREFRONT_HEADERS) if self._storefront_enabled else None
            )
        )
        self._owns_storefront_session = storefront_session is None

    async def close(self) -> None:
        await self._client.aclose()
        if self._owns_storefront_session and self._storefront_session is not None:
            await self._storefront_session.close()

    async def __aenter__(self) -> "OzonClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    async def fetch_prices(self, skus: list[str]) -> list[OzonPriceInfo]:
        """Fetch current Ozon snapshots, preferring storefront JSON over ImPrice."""
        if not skus:
            return []
        if len(skus) > 1000:
            raise ValueError("ImPrice accepts no more than 1000 SKUs per job")

        storefront_items: list[OzonPriceInfo] = []
        storefront_failed = False
        if self._storefront_enabled:
            for sku in skus:
                try:
                    storefront_items.append(await self._fetch_storefront_price(sku))
                except OzonUnavailableError as exc:
                    storefront_failed = True
                    logger.warning("ozon_storefront_fetch_failed", sku=sku, error=str(exc))

        found_skus = {item.sku for item in storefront_items}
        missing_skus = [sku for sku in skus if sku not in found_skus]
        if not missing_skus:
            return storefront_items

        try:
            imprice_items = await self._fetch_imprice_prices(missing_skus)
        except OzonUnavailableError:
            if storefront_items:
                return storefront_items
            if storefront_failed:
                raise
            raise

        return storefront_items + imprice_items

    async def _fetch_storefront_price(self, sku: str) -> OzonPriceInfo:
        path = quote(f"/product/{sku}/", safe="/")
        last_status: int | None = None
        last_error: str | None = None

        for url_template in OZON_STOREFRONT_URLS:
            url = url_template.format(path=path)
            for attempt in range(settings.ozon_transient_retries + 1):
                try:
                    if self._storefront_session is None:
                        raise OzonUnavailableError("Ozon storefront session is disabled")
                    await ozon_outbound_gate.wait(
                        min_interval_seconds=settings.ozon_request_delay_seconds
                    )
                    response = await self._storefront_session.get(
                        url,
                        timeout=settings.ozon_storefront_timeout_seconds,
                        allow_redirects=False,
                        impersonate=settings.ozon_storefront_impersonate,
                    )
                    last_status = response.status_code
                    if response.status_code in {429, 500, 502, 503, 504} and (
                        attempt < settings.ozon_transient_retries
                    ):
                        await asyncio.sleep(2**attempt)
                        continue
                    if response.status_code != 200:
                        break
                    payload = response.json()
                    item = self._parse_storefront_payload(sku, payload)
                    if item.price is None:
                        break
                    return item
                except (curl_requests.RequestsError, json.JSONDecodeError, ValueError) as exc:
                    last_error = str(exc)
                    if attempt < settings.ozon_transient_retries:
                        await asyncio.sleep(2**attempt)
                        continue
                    break

        detail = f"HTTP {last_status}" if last_status is not None else last_error
        raise OzonUnavailableError(f"Ozon storefront fetch failed for {sku}: {detail}")

    async def _fetch_imprice_prices(self, skus: list[str]) -> list[OzonPriceInfo]:
        """Create an ImPrice job and wait briefly for its result."""
        if not skus:
            return []
        if not self._cabinet_id or not self._api_key:
            raise OzonUnavailableError("ImPrice credentials are not configured")

        headers = {
            "CabinetID": self._cabinet_id,
            "API-Key": self._api_key,
        }
        job_id: str | None = None
        for attempt in range(settings.ozon_transient_retries + 1):
            try:
                await ozon_outbound_gate.wait(
                    min_interval_seconds=settings.ozon_request_delay_seconds
                )
                response = await self._client.post(
                    IMPRICE_JOBS_URL,
                    headers=headers,
                    json={"marketplace": "ozon", "skus": skus},
                )
                response.raise_for_status()
                job_id = str(response.json()["job_id"])
                break
            except httpx.HTTPStatusError as exc:
                if (
                    exc.response.status_code in {429, 500, 502, 503, 504}
                    and attempt < settings.ozon_transient_retries
                ):
                    await asyncio.sleep(2**attempt)
                    continue
                logger.warning(
                    "imprice_job_create_failed",
                    count=len(skus),
                    status=exc.response.status_code,
                )
                raise OzonUnavailableError("ImPrice job creation failed") from exc
            except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
                logger.warning("imprice_job_create_failed", count=len(skus), error=str(exc))
                raise OzonUnavailableError("ImPrice job creation failed") from exc

        if job_id is None:
            raise OzonUnavailableError("ImPrice job creation failed")

        result_url = f"{IMPRICE_JOBS_URL}/{job_id}"
        for _ in range(settings.imprice_result_poll_attempts):
            payload = None
            for attempt in range(settings.ozon_transient_retries + 1):
                try:
                    await ozon_outbound_gate.wait(
                        min_interval_seconds=settings.ozon_request_delay_seconds
                    )
                    response = await self._client.get(result_url, headers=headers)
                    response.raise_for_status()
                    payload = response.json()
                    break
                except httpx.HTTPStatusError as exc:
                    if (
                        exc.response.status_code in {429, 500, 502, 503, 504}
                        and attempt < settings.ozon_transient_retries
                    ):
                        await asyncio.sleep(2**attempt)
                        continue
                    logger.warning(
                        "imprice_job_read_failed",
                        job_id=job_id,
                        status=exc.response.status_code,
                    )
                    raise OzonUnavailableError("ImPrice job result failed") from exc
                except (httpx.HTTPError, ValueError) as exc:
                    logger.warning("imprice_job_read_failed", job_id=job_id, error=str(exc))
                    raise OzonUnavailableError("ImPrice job result failed") from exc

            if payload is None:
                raise OzonUnavailableError("ImPrice job result failed")

            status = payload.get("status")
            if status == "completed":
                return [self._parse_item(item) for item in payload.get("items", [])]
            if status not in {"pending", "processing"}:
                raise OzonUnavailableError(f"Unexpected ImPrice job status: {status}")
            await asyncio.sleep(settings.imprice_result_poll_delay_seconds)

        raise OzonUnavailableError("ImPrice job result timed out")

    @staticmethod
    def _parse_item(raw: dict[str, Any]) -> OzonPriceInfo:
        sku = str(raw.get("sku") or "")
        if raw.get("status") != "found":
            return OzonPriceInfo(sku=sku, price=None, in_stock=False)

        try:
            # ImPrice documents price as the final green storefront price in rubles.
            price = int(Decimal(str(raw["price"])) * 100)
        except (InvalidOperation, KeyError, TypeError, ValueError):
            return OzonPriceInfo(sku=sku, price=None, in_stock=False)
        return OzonPriceInfo(
            sku=sku,
            price=price,
            in_stock=True,
            source="imprice",
            price_details={"source": "imprice", "price_kind": "final_green"},
        )

    @staticmethod
    def _parse_storefront_payload(sku: str, payload: dict[str, Any]) -> OzonPriceInfo:
        states = payload.get("widgetStates")
        if not isinstance(states, dict):
            raise ValueError("Ozon payload has no widgetStates")

        title: str | None = None
        image_url: str | None = None
        image_count: int | None = None
        availability: bool | None = None
        card_price: int | None = None
        regular_price: int | None = None
        original_price: int | None = None
        raw_prices: dict[str, Any] = {}

        for key, raw_value in states.items():
            if not isinstance(raw_value, str):
                continue
            state = _loads_state(raw_value)
            if not isinstance(state, dict):
                continue

            if key.startswith("webProductHeading-"):
                title = _string_or_none(state.get("title")) or title
            elif key.startswith("webProductMainWidget-"):
                payload_sku = _string_or_none(state.get("sku"))
                if payload_sku and payload_sku != sku:
                    logger.debug("ozon_storefront_sku_mismatch", requested=sku, payload=payload_sku)
            elif key.startswith("webGallery-"):
                image_url = _string_or_none(state.get("coverImage")) or image_url
                images = state.get("images")
                if isinstance(images, list):
                    image_count = len(images)
            elif key.startswith("webPrice-"):
                availability = bool(state.get("isAvailable", True))
                card_price = _parse_price_text(state.get("cardPrice")) or card_price
                regular_price = _parse_price_text(state.get("price")) or regular_price
                original_price = _parse_price_text(state.get("originalPrice")) or original_price
                raw_prices = {
                    field: state[field]
                    for field in ("cardPrice", "price", "originalPrice", "pricePerUnit")
                    if field in state
                }
            elif key.startswith("webAspects-"):
                variant = _find_aspect_variant(state, sku)
                if variant is None:
                    continue
                data = variant.get("data") if isinstance(variant.get("data"), dict) else {}
                if card_price is None:
                    card_price = _parse_variant_price(variant.get("price"))
                if title is None:
                    title = _string_or_none(data.get("title"))
                if image_url is None:
                    image_url = _string_or_none(data.get("coverImage"))
                if original_price is None:
                    original_price = _parse_price_text(data.get("originalPrice"))

        price = card_price or regular_price
        in_stock = availability if availability is not None else price is not None
        details = {
            "source": "ozon_storefront",
            "price_kind": "card_price" if card_price is not None else "regular_price",
            "card_price": card_price,
            "regular_price": regular_price,
            "original_price": original_price,
            "raw_prices": raw_prices,
        }
        if image_count is not None:
            details["image_count"] = image_count

        return OzonPriceInfo(
            sku=sku,
            price=price,
            in_stock=in_stock if price is not None else False,
            title=title,
            image_url=image_url,
            regular_price=regular_price,
            original_price=original_price,
            source="ozon_storefront",
            price_details=details,
        )


def _loads_state(value: str) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return None


def _string_or_none(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    return value or None


def _parse_price_text(value: Any) -> int | None:
    if not isinstance(value, str):
        return None
    digits = re.sub(r"\D", "", value)
    if not digits:
        return None
    return int(digits) * 100


def _parse_variant_price(value: Any) -> int | None:
    if isinstance(value, int | float):
        return int(value) * 100
    return _parse_price_text(value)


def _find_aspect_variant(state: dict[str, Any], sku: str) -> dict[str, Any] | None:
    aspects = state.get("aspects")
    if not isinstance(aspects, list):
        return None
    for aspect in aspects:
        if not isinstance(aspect, dict):
            continue
        variants = aspect.get("variants")
        if not isinstance(variants, list):
            continue
        for variant in variants:
            if isinstance(variant, dict) and str(variant.get("sku") or "") == sku:
                return variant
    return None
