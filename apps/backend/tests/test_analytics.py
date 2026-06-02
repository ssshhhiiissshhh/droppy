import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.api.routes.me import get_me
from marketmon.api.routes.subscriptions import (
    UpdateSubscriptionRequest,
    delete_subscription,
    update_subscription,
)
from marketmon.db.models import AnalyticsEvent, Base, Product, Subscription, User
from marketmon.services.analytics import (
    EVENT_MINIAPP_OPEN,
    EVENT_PRODUCT_DELETE,
    EVENT_TARGET_SET,
    track_event,
)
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


async def test_track_event_persists_safe_metadata(session) -> None:
    user_id = 1001
    session.add(User(telegram_id=user_id, username="dev"))
    await session.flush()

    await track_event(
        session,
        event_name="product_add",
        source="bot",
        user_id=user_id,
        product_id=123456,
        metadata={"price": 99000},
    )
    await session.commit()

    event = (
        await session.execute(select(AnalyticsEvent).where(AnalyticsEvent.user_id == user_id))
    ).scalar_one()
    assert event.event_name == "product_add"
    assert event.source == "bot"
    assert event.product_id == 123456
    assert event.event_metadata == {"price": 99000}


async def test_get_me_tracks_miniapp_open(session) -> None:
    user_id = 1002

    await get_me(user_id=user_id, session=session)
    await session.commit()

    event = (
        await session.execute(select(AnalyticsEvent).where(AnalyticsEvent.user_id == user_id))
    ).scalar_one()
    assert event.event_name == EVENT_MINIAPP_OPEN
    assert event.source == "miniapp"
    assert event.event_metadata == {"route": "me"}


async def test_update_target_tracks_event(session) -> None:
    user_id = 1003
    article = 900001
    session.add(User(telegram_id=user_id, username="dev"))
    session.add(
        Product(id=article, external_id=str(article), name="Test product", last_price=120000)
    )
    session.add(Subscription(user_id=user_id, product_id=article, added_price=130000))
    await session.commit()

    await update_subscription(
        product_id=article,
        payload=UpdateSubscriptionRequest(target_price=100000),
        user_id=user_id,
        session=session,
    )
    await session.commit()

    event = (
        await session.execute(
            select(AnalyticsEvent).where(AnalyticsEvent.event_name == EVENT_TARGET_SET)
        )
    ).scalar_one()
    assert event.user_id == user_id
    assert event.product_id == article
    assert event.event_metadata == {"target_price": 100000}


async def test_delete_subscription_tracks_event(session) -> None:
    user_id = 1004
    article = 900002
    session.add(User(telegram_id=user_id, username="dev"))
    session.add(
        Product(id=article, external_id=str(article), name="Test product", last_price=120000)
    )
    session.add(Subscription(user_id=user_id, product_id=article, added_price=130000))
    await session.commit()

    await delete_subscription(product_id=article, user_id=user_id, session=session)
    await session.commit()

    event = (
        await session.execute(
            select(AnalyticsEvent).where(AnalyticsEvent.event_name == EVENT_PRODUCT_DELETE)
        )
    ).scalar_one()
    assert event.user_id == user_id
    assert event.product_id == article


async def test_delete_user_account_removes_personal_analytics(session) -> None:
    user_id = 1005
    session.add(User(telegram_id=user_id, username="dev"))
    await session.flush()
    await track_event(
        session,
        event_name="product_add",
        source="miniapp",
        user_id=user_id,
        product_id=123456,
    )
    await session.commit()

    await delete_user_account(session, user_id)
    await session.commit()

    count = await session.scalar(select(func.count()).select_from(AnalyticsEvent))
    assert count == 0
