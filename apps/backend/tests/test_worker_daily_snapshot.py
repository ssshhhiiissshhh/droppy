"""Тесты daily-snapshot логики в worker — гарантируем, что за стабильную неделю
у товара всё равно появляются точки истории, иначе график за 7д пустой.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.db.models import Base, PriceHistory, Product
from marketmon.worker.jobs import _has_history_point_within, _wb_product_hydration_needs


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def _add_product(session, article=12345) -> Product:
    p = Product(
        id=article, external_id=str(article), name="Test", last_price=10000, last_in_stock=True
    )
    session.add(p)
    await session.commit()
    return p


async def test_no_history_returns_false(session) -> None:
    await _add_product(session)
    now = datetime.now(UTC)
    has = await _has_history_point_within(session, 12345, now, timedelta(hours=24))
    assert has is False


async def test_recent_history_returns_true(session) -> None:
    await _add_product(session)
    now = datetime.now(UTC)
    session.add(
        PriceHistory(
            product_id=12345,
            observed_at=now - timedelta(hours=2),
            price=10000,
            in_stock=True,
        )
    )
    await session.commit()
    has = await _has_history_point_within(session, 12345, now, timedelta(hours=24))
    assert has is True


async def test_old_history_returns_false(session) -> None:
    """Точка двухдневной давности не считается — окно 24 часа."""
    await _add_product(session)
    now = datetime.now(UTC)
    session.add(
        PriceHistory(
            product_id=12345,
            observed_at=now - timedelta(days=2),
            price=10000,
            in_stock=True,
        )
    )
    await session.commit()
    has = await _has_history_point_within(session, 12345, now, timedelta(hours=24))
    assert has is False


async def test_other_product_history_does_not_count(session) -> None:
    """Точка другого товара не должна влиять."""
    await _add_product(session, article=12345)
    await _add_product(session, article=99999)
    now = datetime.now(UTC)
    session.add(
        PriceHistory(
            product_id=99999,
            observed_at=now - timedelta(hours=1),
            price=10000,
            in_stock=True,
        )
    )
    await session.commit()
    has = await _has_history_point_within(session, 12345, now, timedelta(hours=24))
    assert has is False


async def test_exact_boundary(session) -> None:
    """Точка ровно на границе окна — считается."""
    await _add_product(session)
    now = datetime.now(UTC)
    session.add(
        PriceHistory(
            product_id=12345,
            observed_at=now - timedelta(hours=24),
            price=10000,
            in_stock=True,
        )
    )
    await session.commit()
    has = await _has_history_point_within(session, 12345, now, timedelta(hours=24))
    assert has is True


def test_bulk_product_flags_request_hydration() -> None:
    product = Product(
        id=12345,
        marketplace="wildberries",
        external_id="12345",
        name="Test",
        image_url="https://basket-01.wbbasket.ru/guess.webp",
        price_details={"wb_image_verified": False, "wb_history_hydrated": False},
    )

    assert _wb_product_hydration_needs(product, history_count=1) == (True, True)


def test_hydrated_product_does_not_request_hydration() -> None:
    product = Product(
        id=12345,
        marketplace="wildberries",
        external_id="12345",
        name="Test",
        image_url="https://basket-01.wbbasket.ru/verified.webp",
        price_details={"wb_image_verified": True, "wb_history_hydrated": True},
    )

    assert _wb_product_hydration_needs(product, history_count=20) == (False, False)


def test_history_hydration_stops_after_max_attempts(monkeypatch) -> None:
    monkeypatch.setattr("marketmon.worker.jobs.settings.wb_hydration_max_history_attempts", 3)
    product = Product(
        id=12345,
        marketplace="wildberries",
        external_id="12345",
        name="Test",
        image_url="https://basket-01.wbbasket.ru/verified.webp",
        price_details={
            "wb_image_verified": True,
            "wb_history_hydrated": False,
            "wb_history_hydration_attempts": 3,
        },
    )

    assert _wb_product_hydration_needs(product, history_count=1) == (False, False)


def test_null_image_product_requests_hydration() -> None:
    product = Product(
        id=12345,
        marketplace="wildberries",
        external_id="12345",
        name="Test",
        image_url=None,
        price_details={},
    )

    assert _wb_product_hydration_needs(product, history_count=1) == (True, True)
