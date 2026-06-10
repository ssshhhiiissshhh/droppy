from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.db.models import Base, Product, Subscription, User
from marketmon.ozon import OzonPriceInfo
from marketmon.worker import jobs


async def test_ozon_worker_fetches_and_bills_only_funded_active_products(monkeypatch) -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as session:
        session.add_all(
            [
                User(telegram_id=1001, ozon_checks_balance=2),
                User(telegram_id=1002, ozon_checks_balance=0),
                Product(
                    id=5001,
                    marketplace="ozon",
                    external_id="sku-funded",
                    name="Funded",
                    last_price=10000,
                    last_in_stock=True,
                ),
                Product(
                    id=5002,
                    marketplace="ozon",
                    external_id="sku-empty",
                    name="Empty",
                    last_price=10000,
                    last_in_stock=True,
                ),
                Subscription(user_id=1001, product_id=5001, added_price=10000),
                Subscription(user_id=1002, product_id=5002, added_price=10000),
            ]
        )
        await session.commit()

    @asynccontextmanager
    async def test_session():
        async with Session() as session:
            yield session
            await session.commit()

    fetched_skus: list[str] = []

    class FakeOzonClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return None

        async def fetch_prices(self, skus: list[str]) -> list[OzonPriceInfo]:
            fetched_skus.extend(skus)
            return [
                OzonPriceInfo(
                    sku="sku-funded",
                    price=9000,
                    in_stock=True,
                    title="Fresh Ozon title",
                    image_url="https://ir-5.ozone.ru/s3/product.jpg",
                    source="ozon_storefront",
                    price_details={
                        "source": "ozon_storefront",
                        "price_kind": "card_price",
                        "card_price": 9000,
                        "regular_price": 10000,
                    },
                )
            ]

    monkeypatch.setattr(jobs, "get_session", test_session)
    monkeypatch.setattr(jobs, "OzonClient", FakeOzonClient)

    await jobs._poll_ozon_prices(SimpleNamespace(send_message=AsyncMock()))

    async with Session() as session:
        funded_user = await session.get(User, 1001)
        empty_user = await session.get(User, 1002)
        funded_product = await session.get(Product, 5001)
        empty_product = await session.get(Product, 5002)

    assert fetched_skus == ["sku-funded"]
    assert funded_user is not None and funded_user.ozon_checks_balance == 1
    assert empty_user is not None and empty_user.ozon_checks_balance == 0
    assert funded_product is not None and funded_product.last_price == 9000
    assert funded_product.name == "Fresh Ozon title"
    assert funded_product.image_url == "https://ir-5.ozone.ru/s3/product.jpg"
    assert funded_product.price_details["source"] == "ozon_storefront"
    assert funded_product.price_details["price_kind"] == "card_price"
    assert funded_product.last_checked_at is not None
    assert empty_product is not None and empty_product.last_checked_at is None

    await engine.dispose()
