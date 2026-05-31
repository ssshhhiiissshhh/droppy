"""Эндпоинты по подпискам: список, добавление, удаление, target_price."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.api.deps import CurrentUserId, DBSession
from marketmon.db.models import Product, Subscription, User
from marketmon.services import products as products_svc
from marketmon.services import subscriptions as subs_svc
from marketmon.services.analytics import (
    EVENT_PRODUCT_ADD,
    EVENT_PRODUCT_DELETE,
    EVENT_TARGET_SET,
    track_event,
)
from marketmon.wb import WBClient, WBUnavailableError

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])

ALLOWED_NOTIFY = {"any_drop", "drop_5pct", "drop_10pct", "below_target"}


class SubscriptionItem(BaseModel):
    article: int
    name: str
    brand: str | None
    image_url: str | None
    last_price: int | None
    last_in_stock: bool | None
    added_price: int
    added_at: str  # ISO timestamp
    target_price: int | None
    notify_on: str
    paused: bool


class AddSubscriptionRequest(BaseModel):
    article: int


class UpdateSubscriptionRequest(BaseModel):
    # target_price — три состояния: не передано (не трогаем), null (очистить), int (установить).
    # Поэтому в роуте проверяем через model_fields_set, а не `is not None`.
    target_price: int | None = Field(default=None, ge=0)
    notify_on: str | None = None
    paused: bool | None = None


@router.get("", response_model=list[SubscriptionItem])
async def list_subscriptions(
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> list[SubscriptionItem]:
    stmt = (
        select(Subscription, Product)
        .join(Product, Product.wb_article == Subscription.product_id)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.added_at.desc())
    )
    rows = (await session.execute(stmt)).all()
    return [
        SubscriptionItem(
            article=p.wb_article,
            name=p.name,
            brand=p.brand,
            image_url=p.image_url,
            last_price=p.last_price,
            last_in_stock=p.last_in_stock,
            added_price=s.added_price,
            added_at=s.added_at.isoformat(),
            target_price=s.target_price,
            notify_on=s.notify_on,
            paused=s.paused,
        )
        for s, p in rows
    ]


@router.post("", response_model=SubscriptionItem, status_code=status.HTTP_201_CREATED)
async def add_subscription(
    payload: AddSubscriptionRequest,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> SubscriptionItem:
    if not await subs_svc.can_add_more(session, user_id):
        limit = await subs_svc.get_user_slot_limit(session, user_id)
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Slot limit reached ({limit})")

    # Подтягиваем товар с WB
    try:
        async with WBClient() as wb:
            cards = await wb.fetch_cards([payload.article])
    except WBUnavailableError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Wildberries is temporarily unavailable",
        ) from exc
    if not cards:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found on WB")
    card = cards[0]
    product = await products_svc.upsert_product(session, card)

    # История цен — лениво, но раз уж добавили — заливаем
    async with WBClient() as wb:
        history = await wb.fetch_price_history(payload.article)
    if history:
        await products_svc.bulk_insert_history(session, product.wb_article, history)
    await products_svc.insert_current_price_snapshot(
        session,
        product.wb_article,
        card.price,
        card.in_stock,
    )

    user_row = await session.get(User, user_id)
    default_notify = user_row.default_notify_on if user_row else "any_drop"
    sub = Subscription(
        user_id=user_id,
        product_id=product.wb_article,
        added_price=card.price or 0,
        notify_on=default_notify,
    )
    session.add(sub)
    await session.flush()
    await track_event(
        session,
        event_name=EVENT_PRODUCT_ADD,
        source="miniapp",
        user_id=user_id,
        product_id=product.wb_article,
        metadata={"price": sub.added_price},
    )

    return SubscriptionItem(
        article=product.wb_article,
        name=product.name,
        brand=product.brand,
        image_url=product.image_url,
        last_price=product.last_price,
        last_in_stock=product.last_in_stock,
        added_price=sub.added_price,
        added_at=sub.added_at.isoformat(),
        target_price=sub.target_price,
        notify_on=sub.notify_on,
        paused=sub.paused,
    )


@router.patch("/{article}", response_model=SubscriptionItem)
async def update_subscription(
    article: int,
    payload: UpdateSubscriptionRequest,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> SubscriptionItem:
    stmt = select(Subscription).where(
        Subscription.user_id == user_id, Subscription.product_id == article
    )
    sub = (await session.execute(stmt)).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")

    fields_set = payload.model_fields_set
    if "target_price" in fields_set:
        # Может быть int (поставить цель) или None (очистить)
        sub.target_price = payload.target_price
        await track_event(
            session,
            event_name=EVENT_TARGET_SET,
            source="miniapp",
            user_id=user_id,
            product_id=article,
            metadata={"target_price": payload.target_price},
        )
    if "notify_on" in fields_set and payload.notify_on is not None:
        if payload.notify_on not in ALLOWED_NOTIFY:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"notify_on must be one of {sorted(ALLOWED_NOTIFY)}",
            )
        sub.notify_on = payload.notify_on
    if "paused" in fields_set and payload.paused is not None:
        sub.paused = payload.paused

    await session.flush()

    product = (
        await session.execute(select(Product).where(Product.wb_article == article))
    ).scalar_one()

    return SubscriptionItem(
        article=product.wb_article,
        name=product.name,
        brand=product.brand,
        image_url=product.image_url,
        last_price=product.last_price,
        last_in_stock=product.last_in_stock,
        added_price=sub.added_price,
        added_at=sub.added_at.isoformat(),
        target_price=sub.target_price,
        notify_on=sub.notify_on,
        paused=sub.paused,
    )


@router.delete("/{article}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription(
    article: int,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> None:
    result = await session.execute(
        delete(Subscription).where(
            Subscription.user_id == user_id, Subscription.product_id == article
        )
    )
    if result.rowcount:
        await track_event(
            session,
            event_name=EVENT_PRODUCT_DELETE,
            source="miniapp",
            user_id=user_id,
            product_id=article,
        )
