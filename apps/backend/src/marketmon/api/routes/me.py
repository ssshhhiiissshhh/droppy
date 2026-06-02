"""GET/PATCH /me — настройки текущего пользователя."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.api.deps import CurrentUserId, DBSession
from marketmon.db.models import User
from marketmon.services.analytics import EVENT_ACCOUNT_DELETE, EVENT_MINIAPP_OPEN, track_event
from marketmon.services.users import delete_user_account

router = APIRouter(prefix="/me", tags=["me"])

ALLOWED_NOTIFY = {"any_drop", "drop_5pct", "drop_10pct", "below_target"}


class MeResponse(BaseModel):
    telegram_id: int
    username: str | None
    notifications_enabled: bool
    notify_back_in_stock: bool
    default_notify_on: str
    ozon_checks_balance: int


class UpdateMeRequest(BaseModel):
    notifications_enabled: bool | None = None
    notify_back_in_stock: bool | None = None
    default_notify_on: str | None = None


async def _get_or_create(session: AsyncSession, user_id: int) -> User:
    user = (
        await session.execute(select(User).where(User.telegram_id == user_id))
    ).scalar_one_or_none()
    if user is None:
        # Кто-то открыл miniapp до того как написал боту /start
        user = User(telegram_id=user_id)
        session.add(user)
        await session.flush()
    return user


@router.get("", response_model=MeResponse)
async def get_me(
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> MeResponse:
    user = await _get_or_create(session, user_id)
    await track_event(
        session,
        event_name=EVENT_MINIAPP_OPEN,
        source="miniapp",
        user_id=user_id,
        metadata={"route": "me"},
    )
    return MeResponse(
        telegram_id=user.telegram_id,
        username=user.username,
        notifications_enabled=user.notifications_enabled,
        notify_back_in_stock=user.notify_back_in_stock,
        default_notify_on=user.default_notify_on,
        ozon_checks_balance=user.ozon_checks_balance,
    )


@router.patch("", response_model=MeResponse)
async def update_me(
    payload: UpdateMeRequest,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> MeResponse:
    user = await _get_or_create(session, user_id)

    if payload.notifications_enabled is not None:
        user.notifications_enabled = payload.notifications_enabled
    if payload.notify_back_in_stock is not None:
        user.notify_back_in_stock = payload.notify_back_in_stock
    if payload.default_notify_on is not None:
        if payload.default_notify_on not in ALLOWED_NOTIFY:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"default_notify_on must be one of {sorted(ALLOWED_NOTIFY)}",
            )
        user.default_notify_on = payload.default_notify_on

    await session.flush()

    return MeResponse(
        telegram_id=user.telegram_id,
        username=user.username,
        notifications_enabled=user.notifications_enabled,
        notify_back_in_stock=user.notify_back_in_stock,
        default_notify_on=user.default_notify_on,
        ozon_checks_balance=user.ozon_checks_balance,
    )


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def delete_me(
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> None:
    await delete_user_account(session, user_id)
    await track_event(session, event_name=EVENT_ACCOUNT_DELETE, source="miniapp")
