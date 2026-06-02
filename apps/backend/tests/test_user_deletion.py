from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.db.models import AlertLog, Base, Product, Subscription, User
from marketmon.services.users import delete_user_account


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def _count(session, model) -> int:
    result = await session.execute(select(func.count()).select_from(model))
    return int(result.scalar_one())


async def test_delete_user_account_removes_personal_data_but_keeps_product(session) -> None:
    user_id = 1001
    referred_id = 1002
    article = 123456

    session.add_all(
        [
            User(telegram_id=user_id, username="owner"),
            User(telegram_id=referred_id, username="friend", referred_by=user_id),
            Product(
                id=article,
                external_id=str(article),
                name="Test product",
                last_price=10000,
                last_in_stock=True,
            ),
            Subscription(user_id=user_id, product_id=article, added_price=11000),
            AlertLog(
                id=1,
                user_id=user_id,
                product_id=article,
                alert_type="any_drop",
                triggered_price=9000,
                sent_at=datetime.now(UTC),
            ),
        ]
    )
    await session.commit()

    result = await delete_user_account(session, user_id)
    await session.commit()

    assert result.user_deleted is True
    assert result.subscriptions_deleted == 1
    assert result.alerts_deleted == 1
    assert result.referrals_cleared == 1
    assert await session.get(User, user_id) is None
    assert await session.get(Product, article) is not None
    assert await _count(session, Subscription) == 0
    assert await _count(session, AlertLog) == 0

    referred = await session.get(User, referred_id)
    assert referred is not None
    assert referred.referred_by is None


async def test_delete_user_account_is_idempotent(session) -> None:
    result = await delete_user_account(session, 404)
    await session.commit()

    assert result.user_deleted is False
    assert result.subscriptions_deleted == 0
    assert result.alerts_deleted == 0
    assert result.referrals_cleared == 0
