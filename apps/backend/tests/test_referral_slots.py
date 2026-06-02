import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.api.routes.dashboard import get_dashboard
from marketmon.db.models import Base, Product, Subscription, User
from marketmon.services.subscriptions import can_add_more, get_user_slot_limit


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def test_referrals_increase_slot_limit(session) -> None:
    inviter_id = 1001
    session.add_all(
        [
            User(telegram_id=inviter_id, username="inviter"),
            User(telegram_id=1002, username="friend", referred_by=inviter_id),
        ]
    )
    await session.commit()

    assert await get_user_slot_limit(session, inviter_id) == 25

    dashboard = await get_dashboard(user_id=inviter_id, session=session)
    assert dashboard.referrals_count == 1
    assert dashboard.slot_limit == 25


async def test_referral_slots_are_used_by_add_limit(session) -> None:
    inviter_id = 2001
    session.add(User(telegram_id=inviter_id, username="inviter"))
    session.add(User(telegram_id=2002, username="friend", referred_by=inviter_id))
    for i in range(25):
        article = 900000 + i
        session.add(
            Product(id=article, external_id=str(article), name=f"Product {i}", last_price=10000)
        )
        session.add(Subscription(user_id=inviter_id, product_id=article, added_price=10000))
    await session.commit()

    assert await get_user_slot_limit(session, inviter_id) == 25
    assert await can_add_more(session, inviter_id) is False
