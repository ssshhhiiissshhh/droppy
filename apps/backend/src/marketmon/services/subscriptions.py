"""Подписки пользователей на товары + лимиты."""

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.config import settings
from marketmon.db.models import Product, Subscription, User


async def get_user_slot_limit(session: AsyncSession, telegram_id: int) -> int:
    """Базовый лимит + бонус за рефералов."""
    result = await session.execute(select(User.slot_bonus).where(User.telegram_id == telegram_id))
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


async def list_user_subscriptions(
    session: AsyncSession, telegram_id: int
) -> list[tuple[Subscription, Product]]:
    """Все подписки пользователя вместе с товарами. Сортировка: свежие сверху."""
    result = await session.execute(
        select(Subscription, Product)
        .join(Product, Subscription.product_id == Product.wb_article)
        .where(Subscription.user_id == telegram_id)
        .order_by(Subscription.added_at.desc())
    )
    return [(sub, prod) for sub, prod in result.all()]


async def delete_subscription(session: AsyncSession, telegram_id: int, article: int) -> bool:
    """Удалить подписку. Возвращает True если что-то удалили."""
    result = await session.execute(
        delete(Subscription).where(
            Subscription.user_id == telegram_id,
            Subscription.product_id == article,
        )
    )
    return (result.rowcount or 0) > 0


async def set_subscription_paused(
    session: AsyncSession,
    telegram_id: int,
    article: int,
    paused: bool,
) -> bool:
    """Поставить подписку на паузу или возобновить. Возвращает True если нашли."""
    result = await session.execute(
        update(Subscription)
        .where(
            Subscription.user_id == telegram_id,
            Subscription.product_id == article,
        )
        .values(paused=paused)
    )
    return (result.rowcount or 0) > 0
