"""Дашборд: сводные метрики и недавние изменения по подпискам юзера."""

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.api.deps import CurrentUserId, DBSession
from marketmon.db.models import Product, Subscription, User
from marketmon.services.analytics import EVENT_MINIAPP_OPEN, track_event
from marketmon.services.referrals import SLOT_BONUS_PER_REFERRAL

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class DashboardResponse(BaseModel):
    tracked_count: int
    saved_kopecks: int  # суммарная экономия в копейках
    referrals_count: int
    slot_limit: int
    slot_used: int
    ozon_checks_balance: int


@router.get("", response_model=DashboardResponse)
async def get_dashboard(
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> DashboardResponse:
    """Свод метрик для главного экрана mini app."""
    from marketmon.config import settings

    user = await session.get(User, user_id)
    if user is None:
        # Mini App can be opened directly before the user sends /start to the bot.
        user = User(telegram_id=user_id)
        session.add(user)
        await session.flush()

    await track_event(
        session,
        event_name=EVENT_MINIAPP_OPEN,
        source="miniapp",
        user_id=user_id,
        metadata={"route": "dashboard"},
    )

    # Сколько отслеживается
    tracked = (
        await session.scalar(
            select(func.count()).select_from(Subscription).where(Subscription.user_id == user_id)
        )
        or 0
    )

    # Сколько сэкономлено: сумма (added_price - last_price), где last_price < added_price
    saved_query = (
        select(func.coalesce(func.sum(Subscription.added_price - Product.last_price), 0))
        .join(Product, Product.id == Subscription.product_id)
        .where(
            Subscription.user_id == user_id,
            Product.last_price.is_not(None),
            Product.last_price < Subscription.added_price,
        )
    )
    saved = await session.scalar(saved_query) or 0

    # Рефералы
    referrals = (
        await session.scalar(
            select(func.count()).select_from(User).where(User.referred_by == user_id)
        )
        or 0
    )

    # Слоты: ручной бонус + бонус за каждого пришедшего друга.
    bonus = user.slot_bonus
    ozon_checks_balance = user.ozon_checks_balance
    referral_bonus = int(referrals) * SLOT_BONUS_PER_REFERRAL
    limit = settings.free_tier_slots + int(bonus) + referral_bonus

    return DashboardResponse(
        tracked_count=int(tracked),
        saved_kopecks=int(saved),
        referrals_count=int(referrals),
        slot_limit=int(limit),
        slot_used=int(tracked),
        ozon_checks_balance=int(ozon_checks_balance),
    )
