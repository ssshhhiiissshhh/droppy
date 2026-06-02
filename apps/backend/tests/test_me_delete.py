import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.api.routes.me import delete_me
from marketmon.db.models import Base, Product, Subscription, User


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def test_delete_me_endpoint_removes_current_user_data(session) -> None:
    user_id = 5001
    article = 900001

    session.add_all(
        [
            User(telegram_id=user_id, username="dev"),
            Product(
                id=article,
                external_id=str(article),
                name="Test product",
                last_price=10000,
                last_in_stock=True,
            ),
            Subscription(user_id=user_id, product_id=article, added_price=12000),
        ]
    )
    await session.commit()

    await delete_me(user_id=user_id, session=session)
    await session.commit()

    assert await session.get(User, user_id) is None
    assert await session.get(Product, article) is not None

    subscriptions_count = await session.scalar(select(func.count()).select_from(Subscription))
    assert subscriptions_count == 0
