"""GET /products/{article}/history не должен возвращать точки с price=0.

Такие точки попали в БД из старой логики (`card.price or 0`), когда товар
исчезал с WB. На графике они выглядят как ложный скачок к нулю.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.db.models import Base, PriceHistory, Product


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def test_zero_price_filtered_from_history_query(session) -> None:
    """Проверяем сам SQL where: price > 0 отсекает нули."""
    article = 12345
    session.add(
        Product(
            id=article, external_id=str(article), name="t", last_price=10000, last_in_stock=True
        )
    )
    now = datetime.now(UTC)
    session.add_all(
        [
            PriceHistory(
                product_id=article, observed_at=now - timedelta(days=3), price=10000, in_stock=True
            ),
            PriceHistory(
                product_id=article, observed_at=now - timedelta(days=2), price=0, in_stock=False
            ),
            PriceHistory(
                product_id=article, observed_at=now - timedelta(days=1), price=9500, in_stock=True
            ),
        ]
    )
    await session.commit()

    # Эмулируем тот же where, что в роуте
    from sqlalchemy import select

    stmt = (
        select(PriceHistory)
        .where(
            PriceHistory.product_id == article,
            PriceHistory.observed_at >= now - timedelta(days=7),
            PriceHistory.price > 0,
        )
        .order_by(PriceHistory.observed_at.asc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    assert [r.price for r in rows] == [10000, 9500]
