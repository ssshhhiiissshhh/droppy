"""User account lifecycle helpers."""

from dataclasses import dataclass

from sqlalchemy import delete, update
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.db.models import AlertLog, AnalyticsEvent, Subscription, User


@dataclass(frozen=True)
class AccountDeletionResult:
    user_deleted: bool
    subscriptions_deleted: int
    alerts_deleted: int
    referrals_cleared: int


def _rowcount(value: int | None) -> int:
    return int(value or 0)


async def delete_user_account(session: AsyncSession, telegram_id: int) -> AccountDeletionResult:
    """Delete personal user data while keeping shared product price history intact."""
    alerts = await session.execute(delete(AlertLog).where(AlertLog.user_id == telegram_id))
    await session.execute(delete(AnalyticsEvent).where(AnalyticsEvent.user_id == telegram_id))
    subscriptions = await session.execute(
        delete(Subscription).where(Subscription.user_id == telegram_id)
    )
    referrals = await session.execute(
        update(User).where(User.referred_by == telegram_id).values(referred_by=None)
    )
    user = await session.execute(delete(User).where(User.telegram_id == telegram_id))

    return AccountDeletionResult(
        user_deleted=_rowcount(user.rowcount) > 0,
        subscriptions_deleted=_rowcount(subscriptions.rowcount),
        alerts_deleted=_rowcount(alerts.rowcount),
        referrals_cleared=_rowcount(referrals.rowcount),
    )
