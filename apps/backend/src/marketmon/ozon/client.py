"""ImPrice client for buyer-facing Ozon prices."""

import asyncio
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
import structlog

from marketmon.config import settings

logger = structlog.get_logger(__name__)

IMPRICE_JOBS_URL = "https://parser-b.imprice.ru/api/v1/prices/jobs"


class OzonUnavailableError(RuntimeError):
    """The configured Ozon price source is unavailable."""


@dataclass(frozen=True, slots=True)
class OzonPriceInfo:
    """One Ozon SKU returned by ImPrice."""

    sku: str
    price: int | None  # kopecks
    in_stock: bool


class OzonClient:
    """Thin async wrapper around the ImPrice jobs API."""

    def __init__(
        self,
        *,
        cabinet_id: str | None = None,
        api_key: str | None = None,
        timeout: float = 15.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self._cabinet_id = cabinet_id or settings.imprice_cabinet_id
        configured_api_key = settings.imprice_api_key
        self._api_key = api_key or (
            configured_api_key.get_secret_value() if configured_api_key is not None else None
        )
        self._client = httpx.AsyncClient(timeout=timeout, transport=transport)

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "OzonClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    async def fetch_prices(self, skus: list[str]) -> list[OzonPriceInfo]:
        """Create an ImPrice job and wait briefly for its result."""
        if not skus:
            return []
        if len(skus) > 1000:
            raise ValueError("ImPrice accepts no more than 1000 SKUs per job")
        if not self._cabinet_id or not self._api_key:
            raise OzonUnavailableError("ImPrice credentials are not configured")

        headers = {
            "CabinetID": self._cabinet_id,
            "API-Key": self._api_key,
        }
        try:
            response = await self._client.post(
                IMPRICE_JOBS_URL,
                headers=headers,
                json={"marketplace": "ozon", "skus": skus},
            )
            response.raise_for_status()
            job_id = str(response.json()["job_id"])
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            logger.warning("imprice_job_create_failed", count=len(skus), error=str(exc))
            raise OzonUnavailableError("ImPrice job creation failed") from exc

        result_url = f"{IMPRICE_JOBS_URL}/{job_id}"
        for _ in range(settings.imprice_result_poll_attempts):
            try:
                response = await self._client.get(result_url, headers=headers)
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning("imprice_job_read_failed", job_id=job_id, error=str(exc))
                raise OzonUnavailableError("ImPrice job result failed") from exc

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
        return OzonPriceInfo(sku=sku, price=price, in_stock=True)
