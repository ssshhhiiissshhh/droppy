"""Когда WB возвращает price=None (товар исчез), last_price не должен затираться.

Логика: товар закончился — снимаем галку in_stock, но цену сохраняем последнюю
известную, иначе карточка теряет осмысленную цифру.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.db.models import Base, Product


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def test_last_price_preserved_when_card_price_none(session) -> None:
    """Условная логика из poll_prices_job: if card.price is not None: ..."""
    article = 12345
    session.add(
        Product(
            id=article, external_id=str(article), name="t", last_price=10000, last_in_stock=True
        )
    )
    await session.commit()

    # Эмулируем приход карточки без цены (товар исчез)
    card_price: int | None = None
    card_in_stock = False
    now = datetime.now(UTC)

    db_product = await session.get(Product, article)
    assert db_product is not None
    if card_price is not None:
        db_product.last_price = card_price
    db_product.last_in_stock = card_in_stock
    db_product.last_checked_at = now
    await session.commit()

    db_product = await session.get(Product, article)
    assert db_product.last_price == 10000  # цена сохранена
    assert db_product.last_in_stock is False  # но "нет в наличии"


async def test_last_price_updated_when_card_has_price(session) -> None:
    """Когда цена есть — нормально обновляем."""
    article = 12345
    session.add(
        Product(
            id=article, external_id=str(article), name="t", last_price=10000, last_in_stock=True
        )
    )
    await session.commit()

    card_price = 9500
    db_product = await session.get(Product, article)
    if card_price is not None:
        db_product.last_price = card_price
    await session.commit()

    db_product = await session.get(Product, article)
    assert db_product.last_price == 9500
