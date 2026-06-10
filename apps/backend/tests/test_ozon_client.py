"""ImPrice-backed Ozon client tests."""

import json

import httpx

from marketmon.ozon import OzonClient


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
    ) as ozon:
        items = await ozon.fetch_prices(["2196747681"])

    assert create_attempts == 2
    assert items[0].price == 2_110_000


def test_parse_not_found_item() -> None:
    item = OzonClient._parse_item({"sku": "123", "status": "not_found"})
    assert item.sku == "123"
    assert item.price is None
    assert item.in_stock is False
