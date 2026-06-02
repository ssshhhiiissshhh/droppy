from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from marketmon.api.routes.dashboard import get_dashboard
from marketmon.api.routes.subscriptions import AddSubscriptionRequest, add_subscription
from marketmon.bot.handlers.payments import answer_pre_checkout, cb_buy_ozon_checks
from marketmon.db.models import Base, Product, Subscription, User
from marketmon.services.ozon_checks import (
    OZON_CHECK_PACKAGES,
    activate_referral_bonus,
    apply_stars_purchase,
    consume_ozon_check,
    consume_ozon_checks_for_product,
    get_ozon_checks_balance,
)


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as s:
        yield s
    await engine.dispose()


async def test_new_user_starts_with_30_ozon_checks(session) -> None:
    session.add(User(telegram_id=1001))
    await session.flush()

    assert await get_ozon_checks_balance(session, 1001) == 30


async def test_dashboard_creates_direct_miniapp_user_with_initial_balance(session) -> None:
    dashboard = await get_dashboard(user_id=1001, session=session)

    assert dashboard.ozon_checks_balance == 30
    assert await get_ozon_checks_balance(session, 1001) == 30


async def test_immediate_ozon_check_consumes_available_balance(session) -> None:
    session.add(User(telegram_id=1001, ozon_checks_balance=1))
    await session.flush()

    assert await consume_ozon_check(session, 1001) is True
    assert await get_ozon_checks_balance(session, 1001) == 0
    assert await consume_ozon_check(session, 1001) is False


async def test_referral_bonus_is_granted_once_after_activation(session) -> None:
    session.add_all(
        [
            User(telegram_id=1001),
            User(telegram_id=1002, referred_by=1001),
        ]
    )
    await session.flush()

    assert await activate_referral_bonus(session, 1002) == 1001
    assert await get_ozon_checks_balance(session, 1001) == 60
    assert await activate_referral_bonus(session, 1002) is None
    assert await get_ozon_checks_balance(session, 1001) == 60


async def test_worker_bills_only_active_funded_subscribers(session) -> None:
    session.add_all(
        [
            User(telegram_id=1001, ozon_checks_balance=2),
            User(telegram_id=1002, ozon_checks_balance=2),
            User(telegram_id=1003, ozon_checks_balance=0),
            Product(id=5001, marketplace="ozon", external_id="sku", name="Ozon товар"),
            Subscription(user_id=1001, product_id=5001, added_price=10000),
            Subscription(user_id=1002, product_id=5001, added_price=10000, paused=True),
            Subscription(user_id=1003, product_id=5001, added_price=10000),
        ]
    )
    await session.flush()

    assert await consume_ozon_checks_for_product(session, 5001) == {1001}
    assert await get_ozon_checks_balance(session, 1001) == 1
    assert await get_ozon_checks_balance(session, 1002) == 2
    assert await get_ozon_checks_balance(session, 1003) == 0


async def test_stars_purchase_is_idempotent(session) -> None:
    session.add(User(telegram_id=1001))
    await session.flush()
    package = OZON_CHECK_PACKAGES["ozon_100"]

    credited = await apply_stars_purchase(
        session,
        user_id=1001,
        package=package,
        telegram_payment_charge_id="charge-1",
        provider_payment_charge_id="",
    )
    duplicate = await apply_stars_purchase(
        session,
        user_id=1001,
        package=package,
        telegram_payment_charge_id="charge-1",
        provider_payment_charge_id="",
    )

    assert credited is True
    assert duplicate is False
    assert await get_ozon_checks_balance(session, 1001) == 130


async def test_api_rejects_ozon_add_before_provider_call_when_balance_is_empty(session) -> None:
    session.add(User(telegram_id=1001, ozon_checks_balance=0))
    await session.flush()

    with pytest.raises(HTTPException) as exc:
        await add_subscription(
            payload=AddSubscriptionRequest(marketplace="ozon", external_id="sku"),
            user_id=1001,
            session=session,
        )

    assert exc.value.status_code == 402


async def test_pre_checkout_accepts_exact_stars_package() -> None:
    query = SimpleNamespace(
        invoice_payload="ozon_30",
        currency="XTR",
        total_amount=10,
        answer=AsyncMock(),
    )

    await answer_pre_checkout(query)

    query.answer.assert_awaited_once_with(ok=True, error_message=None)


async def test_buy_callback_sends_xtr_invoice() -> None:
    query = SimpleNamespace(
        data="ozon_buy:ozon_30",
        answer=AsyncMock(),
        from_user=SimpleNamespace(id=1001),
        bot=SimpleNamespace(send_invoice=AsyncMock()),
    )

    await cb_buy_ozon_checks(query)

    query.bot.send_invoice.assert_awaited_once()
    kwargs = query.bot.send_invoice.await_args.kwargs
    assert kwargs["currency"] == "XTR"
    assert kwargs["provider_token"] == ""
    assert len(kwargs["prices"]) == 1
    assert kwargs["prices"][0].amount == 10
