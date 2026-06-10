"""ImPrice-backed Ozon client tests."""

import json
from dataclasses import dataclass
from typing import Any

import httpx

from marketmon.ozon import OzonClient


@dataclass
class StubStorefrontResponse:
    status_code: int
    payload: dict[str, Any] | None = None

    def json(self) -> dict[str, Any]:
        if self.payload is None:
            raise ValueError("no json")
        return self.payload


class StubStorefrontSession:
    def __init__(self, responses: list[StubStorefrontResponse]) -> None:
        self.responses = responses
        self.requests: list[tuple[str, dict[str, Any]]] = []

    async def get(self, url: str, **kwargs: Any) -> StubStorefrontResponse:
        self.requests.append((url, kwargs))
        return self.responses.pop(0)

    async def close(self) -> None:
        pass


async def test_fetch_prices_waits_for_job_and_converts_rubles_to_kopecks(monkeypatch) -> None:
    monkeypatch.setattr("marketmon.ozon.client.settings.ozon_request_delay_seconds", 0)
    requests: list[httpx.Request] = []
    result_reads = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal result_reads
        requests.append(request)
        assert request.headers["CabinetID"] == "35"
        assert request.headers["API-Key"] == "test-api-key"
        if request.method == "POST":
            assert json.loads(request.content) == {
                "marketplace": "ozon",
                "skus": ["2196747681"],
            }
            return httpx.Response(200, json={"job_id": "job-1", "status": "pending"})

        result_reads += 1
        if result_reads == 1:
            return httpx.Response(200, json={"job_id": "job-1", "status": "processing"})
        return httpx.Response(
            200,
            json={
                "job_id": "job-1",
                "status": "completed",
                "items": [{"sku": "2196747681", "status": "found", "price": 21100}],
            },
        )

    transport = httpx.MockTransport(handler)
    async with OzonClient(
        cabinet_id="35",
        api_key="test-api-key",
        transport=transport,
        storefront_enabled=False,
    ) as ozon:
        items = await ozon.fetch_prices(["2196747681"])

    assert len(requests) == 3
    assert len(items) == 1
    assert items[0].sku == "2196747681"
    assert items[0].price == 2_110_000
    assert items[0].in_stock is True


async def test_fetch_prices_retries_transient_job_create(monkeypatch) -> None:
    monkeypatch.setattr("marketmon.ozon.client.settings.ozon_request_delay_seconds", 0)
    monkeypatch.setattr("marketmon.ozon.client.settings.ozon_transient_retries", 1)

    create_attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal create_attempts
        if request.method == "POST":
            create_attempts += 1
            if create_attempts == 1:
                return httpx.Response(502)
            return httpx.Response(200, json={"job_id": "job-1"})

        return httpx.Response(
            200,
            json={
                "job_id": "job-1",
                "status": "completed",
                "items": [{"sku": "2196747681", "status": "found", "price": 21100}],
            },
        )

    transport = httpx.MockTransport(handler)
    async with OzonClient(
        cabinet_id="35",
        api_key="test-api-key",
        transport=transport,
        storefront_enabled=False,
    ) as ozon:
        items = await ozon.fetch_prices(["2196747681"])

    assert create_attempts == 2
    assert items[0].price == 2_110_000


def test_parse_not_found_item() -> None:
    item = OzonClient._parse_item({"sku": "123", "status": "not_found"})
    assert item.sku == "123"
    assert item.price is None
    assert item.in_stock is False


def test_parse_storefront_payload_prefers_ozon_card_price() -> None:
    payload = {
        "widgetStates": {
            "webProductHeading-1-default-1": json.dumps(
                {"title": "Дрип кофе Tasty Coffee Колумбия Декаф"}
            ),
            "webProductMainWidget-1-default-1": json.dumps({"sku": "795778588"}),
            "webGallery-1-default-1": json.dumps(
                {
                    "coverImage": "https://ir-5.ozone.ru/s3/product.jpg",
                    "images": [{"src": "1"}, {"src": "2"}],
                }
            ),
            "webPrice-1-default-1": json.dumps(
                {
                    "isAvailable": True,
                    "cardPrice": "579 ₽",
                    "price": "643 ₽",
                    "originalPrice": "1 087 ₽",
                    "pricePerUnit": "579 ₽",
                }
            ),
        }
    }

    item = OzonClient._parse_storefront_payload("795778588", payload)

    assert item.sku == "795778588"
    assert item.price == 57_900
    assert item.regular_price == 64_300
    assert item.original_price == 108_700
    assert item.in_stock is True
    assert item.title == "Дрип кофе Tasty Coffee Колумбия Декаф"
    assert item.image_url == "https://ir-5.ozone.ru/s3/product.jpg"
    assert item.source == "ozon_storefront"
    assert item.price_details == {
        "source": "ozon_storefront",
        "price_kind": "card_price",
        "card_price": 57_900,
        "regular_price": 64_300,
        "original_price": 108_700,
        "raw_prices": {
            "cardPrice": "579 ₽",
            "price": "643 ₽",
            "originalPrice": "1 087 ₽",
            "pricePerUnit": "579 ₽",
        },
        "image_count": 2,
    }


async def test_fetch_prices_uses_storefront_before_imprice(monkeypatch) -> None:
    monkeypatch.setattr("marketmon.ozon.client.settings.ozon_request_delay_seconds", 0)
    payload = {
        "widgetStates": {
            "webProductHeading-1-default-1": json.dumps({"title": "Ozon title"}),
            "webProductMainWidget-1-default-1": json.dumps({"sku": "sku-1"}),
            "webPrice-1-default-1": json.dumps({"cardPrice": "579 ₽", "price": "643 ₽"}),
        }
    }
    session = StubStorefrontSession([StubStorefrontResponse(200, payload)])

    async with OzonClient(
        storefront_session=session,
        storefront_enabled=True,
        cabinet_id=None,
        api_key=None,
    ) as ozon:
        items = await ozon.fetch_prices(["sku-1"])

    assert len(session.requests) == 1
    assert items == [
        OzonClient._parse_storefront_payload("sku-1", payload),
    ]


async def test_fetch_prices_falls_back_to_imprice_when_storefront_blocked(monkeypatch) -> None:
    monkeypatch.setattr("marketmon.ozon.client.settings.ozon_request_delay_seconds", 0)
    monkeypatch.setattr("marketmon.ozon.client.settings.ozon_transient_retries", 0)
    session = StubStorefrontSession(
        [
            StubStorefrontResponse(403),
            StubStorefrontResponse(403),
            StubStorefrontResponse(403),
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={"job_id": "job-1"})
        return httpx.Response(
            200,
            json={
                "job_id": "job-1",
                "status": "completed",
                "items": [{"sku": "sku-1", "status": "found", "price": 21100}],
            },
        )

    transport = httpx.MockTransport(handler)
    async with OzonClient(
        cabinet_id="35",
        api_key="test-api-key",
        transport=transport,
        storefront_session=session,
        storefront_enabled=True,
    ) as ozon:
        items = await ozon.fetch_prices(["sku-1"])

    assert len(session.requests) == 3
    assert len(items) == 1
    assert items[0].source == "imprice"
    assert items[0].price == 2_110_000
