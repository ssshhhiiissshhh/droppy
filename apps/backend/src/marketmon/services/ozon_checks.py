"""Ozon check credits, referral rewards and Telegram Stars packages."""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.db.models import OzonCheckPurchase, Subscription, User

OZON_INITIAL_CHECKS = 30
OZON_REFERRAL_BONUS_CHECKS = 30


@dataclass(frozen=True)
class OzonCheckPackage:
    code: str
    checks: int
    stars: int


OZON_CHECK_PACKAGES = {
    package.code: package
    for package in (
        OzonCheckPackage(code="ozon_30", checks=30, stars=10),
        OzonCheckPackage(code="ozon_100", checks=100, stars=30),
        OzonCheckPackage(code="ozon_300", checks=300, stars=90),
    )
}


async def get_ozon_checks_balance(session: AsyncSession, user_id: int) -> int:
    balance = await session.scalar(
        select(User.ozon_checks_balance).where(User.telegram_id == user_id)
    )
    return int(balance or 0)


async def has_ozon_checks(session: AsyncSession, user_id: int) -> bool:
    return await get_ozon_checks_balance(session, user_id) > 0


async def consume_ozon_check(session: AsyncSession, user_id: int) -> bool:
    """Consume one check if available. Used by immediate checks when adding a SKU."""
    user = await session.scalar(
        update(User)
        .where(User.telegram_id == user_id, User.ozon_checks_balance > 0)
        .values(ozon_checks_balance=User.ozon_checks_balance - 1)
        .returning(User.telegram_id)
    )
    return user is not None


async def consume_ozon_checks_for_product(session: AsyncSession, product_id: int) -> set[int]:
    """Charge active funded subscribers once after a worker check succeeds."""
    eligible_users = select(Subscription.user_id).where(
        Subscription.product_id == product_id,
        Subscription.paused.is_(False),
    )
    users = (
        (
            await session.execute(
                update(User)
                .where(
                    User.telegram_id.in_(eligible_users),
                    User.ozon_checks_balance > 0,
                )
                .values(ozon_checks_balance=User.ozon_checks_balance - 1)
                .returning(User.telegram_id)
            )
        )
        .scalars()
        .all()
    )
    return set(users)


async def activate_referral_bonus(session: AsyncSession, user_id: int) -> int | None:
    """Grant an inviter Ozon credits once, after the friend's first valid subscription."""
    referrer_id = await session.scalar(
        update(User)
        .where(
            User.telegram_id == user_id,
            User.referred_by.is_not(None),
            User.referral_activated_at.is_(None),
        )
        .values(referral_activated_at=datetime.now(UTC))
        .returning(User.referred_by)
    )
    if referrer_id is None:
        return None
    await session.execute(
        update(User)
        .where(User.telegram_id == referrer_id)
        .values(ozon_checks_balance=User.ozon_checks_balance + OZON_REFERRAL_BONUS_CHECKS)
    )
    return int(referrer_id)


async def apply_stars_purchase(
    session: AsyncSession,
    *,
    user_id: int,
    package: OzonCheckPackage,
    telegram_payment_charge_id: str,
    provider_payment_charge_id: str,
) -> bool:
    """Credit a paid package exactly once for a Telegram charge ID."""
    purchase_id = await session.scalar(
        insert(OzonCheckPurchase)
        .values(
            user_id=user_id,
            telegram_payment_charge_id=telegram_payment_charge_id,
            provider_payment_charge_id=provider_payment_charge_id,
            package_code=package.code,
            stars=package.stars,
            checks=package.checks,
        )
        .on_conflict_do_nothing(index_elements=["telegram_payment_charge_id"])
        .returning(OzonCheckPurchase.id)
    )
    if purchase_id is None:
        return False
    await session.execute(
        update(User)
        .where(User.telegram_id == user_id)
        .values(ozon_checks_balance=User.ozon_checks_balance + package.checks)
    )
    return True
