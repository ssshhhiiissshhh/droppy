"""Подписки пользователей на товары + лимиты."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.config import settings
from marketmon.db.models import Subscription, User


async def get_user_slot_limit(session: AsyncSession, telegram_id: int) -> int:
    """Базовый лимит + бонус за рефералов."""
    result = await session.execute(
        select(User.slot_bonus).where(User.telegram_id == telegram_id)
    )
    bonus = result.scalar_one_or_none() or 0
    return settings.free_tier_slots + bonus


async def get_user_subscription_count(session: AsyncSession, telegram_id: int) -> int:
    result = await session.execute(
        select(func.count()).select_from(Subscription).where(Subscription.user_id == telegram_id)
    )
    return int(result.scalar_one() or 0)


async def can_add_more(session: AsyncSession, telegram_id: int) -> bool:
    limit = await get_user_slot_limit(session, telegram_id)
    used = await get_user_subscription_count(session, telegram_id)
    return used < limit
