"""Текущая цена карточки WB должна сразу попадать в историю для графика."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest

from marketmon.services.products import insert_current_price_snapshot
from marketmon.wb.client import PricePoint


@pytest.mark.asyncio
async def test_insert_current_price_snapshot_adds_card_price() -> None:
    session = AsyncMock()
    observed_at = datetime(2026, 5, 31, 12, 34, 56, tzinfo=UTC)

    with patch(
        "marketmon.services.products.bulk_insert_history",
        new_callable=AsyncMock,
        return_value=1,
    ) as bulk_insert:
        inserted = await insert_current_price_snapshot(
            session,
            product_id=123456,
            price=2374800,
            in_stock=True,
            observed_at=observed_at,
        )

    assert inserted == 1
    bulk_insert.assert_awaited_once_with(
        session,
        123456,
        [PricePoint(timestamp_unix=1780230896, price=2374800)],
        in_stock=True,
    )


@pytest.mark.asyncio
async def test_insert_current_price_snapshot_skips_missing_price() -> None:
    session = AsyncMock()

    with patch(
        "marketmon.services.products.bulk_insert_history",
        new_callable=AsyncMock,
    ) as bulk_insert:
        inserted = await insert_current_price_snapshot(
            session,
            product_id=123456,
            price=None,
            in_stock=False,
        )

    assert inserted == 0
    bulk_insert.assert_not_awaited()
