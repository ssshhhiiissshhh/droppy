"""Эндпоинты по подпискам: список, добавление, удаление, target_price."""

from typing import Literal

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.api.deps import CurrentUserId, DBSession
from marketmon.api.rate_limit import enforce_user_rate_limit
from marketmon.config import settings
from marketmon.db.models import Product, Subscription, User
from marketmon.ozon import OzonClient, OzonUnavailableError
from marketmon.services import products as products_svc
from marketmon.services import subscriptions as subs_svc
from marketmon.services.analytics import (
    EVENT_PRODUCT_ADD,
    EVENT_PRODUCT_DELETE,
    EVENT_TARGET_SET,
    track_event,
)
from marketmon.services.ozon_checks import (
    activate_referral_bonus,
    consume_ozon_check,
    has_ozon_checks,
)
from marketmon.wb import WBClient, WBUnavailableError

router = APIRouter(prefix="/subscriptions", tags=["subscriptions"])

ALLOWED_NOTIFY = {"any_drop", "drop_5pct", "drop_10pct", "below_target"}


class SubscriptionItem(BaseModel):
    id: int
    article: int | None  # Deprecated: remove after old Mini App builds age out.
    marketplace: str
    external_id: str
    canonical_url: str | None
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
    # article remains accepted for backwards compatibility with older mini app builds.
    article: int | None = None
    marketplace: Literal["wildberries", "ozon"] = "wildberries"
    external_id: str | None = None

    def resolved_external_id(self) -> str:
        if self.external_id:
            return self.external_id
        if self.article is not None:
            return str(self.article)
        raise ValueError("external_id or article is required")


class UpdateSubscriptionRequest(BaseModel):
    # target_price — три состояния: не передано (не трогаем), null (очистить), int (установить).
    # Поэтому в роуте проверяем через model_fields_set, а не `is not None`.
    target_price: int | None = Field(default=None, ge=0)
    notify_on: str | None = None
    paused: bool | None = None


def _reset_price_alert_state(sub: Subscription) -> None:
    sub.last_price_alert_price = None
    sub.last_price_alert_at = None
    sub.max_price_since_alert = None
    sub.target_alert_armed = True


def _legacy_article(product: Product) -> int | None:
    return int(product.external_id) if product.marketplace == "wildberries" else None


@router.get("", response_model=list[SubscriptionItem])
async def list_subscriptions(
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> list[SubscriptionItem]:
    stmt = (
        select(Subscription, Product)
        .join(Product, Product.id == Subscription.product_id)
        .where(Subscription.user_id == user_id)
        .order_by(Subscription.added_at.desc())
    )
    rows = (await session.execute(stmt)).all()
    return [
        SubscriptionItem(
            id=p.id,
            article=_legacy_article(p),
            marketplace=p.marketplace,
            external_id=p.external_id,
            canonical_url=p.canonical_url,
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
    await enforce_user_rate_limit(
        user_id=user_id,
        action="add_subscription",
        limit=settings.api_add_subscription_rate_limit,
        window_seconds=settings.api_add_subscription_rate_window_seconds,
    )

    if not await subs_svc.can_add_more(session, user_id):
        limit = await subs_svc.get_user_slot_limit(session, user_id)
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"Slot limit reached ({limit})")

    try:
        external_id = payload.resolved_external_id()
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    existing = await session.scalar(
        select(Subscription)
        .join(Product, Subscription.product_id == Product.id)
        .where(
            Subscription.user_id == user_id,
            Product.marketplace == payload.marketplace,
            Product.external_id == external_id,
        )
    )
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Product already tracked")

    if payload.marketplace == "wildberries":
        # Подтягиваем товар с WB
        try:
            async with WBClient() as wb:
                cards = await wb.fetch_cards([int(external_id)])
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
            history = await wb.fetch_price_history(int(external_id))
        if history:
            await products_svc.bulk_insert_history(session, product.id, history)
        price = card.price
        in_stock = card.in_stock
    else:
        if not await has_ozon_checks(session, user_id):
            raise HTTPException(
                status.HTTP_402_PAYMENT_REQUIRED,
                "Ozon checks balance is empty",
            )
        try:
            async with OzonClient() as ozon:
                prices = await ozon.fetch_prices([external_id])
        except OzonUnavailableError as exc:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Ozon price source is temporarily unavailable",
            ) from exc
        item = prices[0] if prices else None
        if item is None or item.price is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Product price not found on Ozon")
        if not await consume_ozon_check(session, user_id):
            raise HTTPException(
                status.HTTP_402_PAYMENT_REQUIRED,
                "Ozon checks balance is empty",
            )
        product = await products_svc.upsert_ozon_product(
            session,
            sku=external_id,
            canonical_url=f"https://www.ozon.ru/product/{external_id}/",
            title=item.title,
            image_url=item.image_url,
            price_details=item.price_details,
            price=item.price,
            in_stock=item.in_stock,
        )
        price = item.price
        in_stock = item.in_stock

    await products_svc.insert_current_price_snapshot(
        session,
        product.id,
        price,
        in_stock,
    )

    user_row = await session.get(User, user_id)
    default_notify = user_row.default_notify_on if user_row else "any_drop"
    sub = Subscription(
        user_id=user_id,
        product_id=product.id,
        added_price=price or 0,
        notify_on=default_notify,
    )
    session.add(sub)
    await session.flush()
    await activate_referral_bonus(session, user_id)
    await track_event(
        session,
        event_name=EVENT_PRODUCT_ADD,
        source="miniapp",
        user_id=user_id,
        product_id=product.id,
        metadata={"price": sub.added_price},
    )

    return SubscriptionItem(
        id=product.id,
        article=_legacy_article(product),
        marketplace=product.marketplace,
        external_id=product.external_id,
        canonical_url=product.canonical_url,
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


@router.patch("/{product_id}", response_model=SubscriptionItem)
async def update_subscription(
    product_id: int,
    payload: UpdateSubscriptionRequest,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> SubscriptionItem:
    stmt = select(Subscription).where(
        Subscription.user_id == user_id, Subscription.product_id == product_id
    )
    sub = (await session.execute(stmt)).scalar_one_or_none()
    if sub is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subscription not found")

    fields_set = payload.model_fields_set
    if "target_price" in fields_set:
        # Может быть int (поставить цель) или None (очистить)
        sub.target_price = payload.target_price
        _reset_price_alert_state(sub)
        await track_event(
            session,
            event_name=EVENT_TARGET_SET,
            source="miniapp",
            user_id=user_id,
            product_id=product_id,
            metadata={"target_price": payload.target_price},
        )
    if "notify_on" in fields_set and payload.notify_on is not None:
        if payload.notify_on not in ALLOWED_NOTIFY:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"notify_on must be one of {sorted(ALLOWED_NOTIFY)}",
            )
        sub.notify_on = payload.notify_on
        _reset_price_alert_state(sub)
    if "paused" in fields_set and payload.paused is not None:
        sub.paused = payload.paused

    await session.flush()

    product = (await session.execute(select(Product).where(Product.id == product_id))).scalar_one()

    return SubscriptionItem(
        id=product.id,
        article=_legacy_article(product),
        marketplace=product.marketplace,
        external_id=product.external_id,
        canonical_url=product.canonical_url,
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


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription(
    product_id: int,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> None:
    result = await session.execute(
        delete(Subscription).where(
            Subscription.user_id == user_id, Subscription.product_id == product_id
        )
    )
    if result.rowcount:
        await track_event(
            session,
            event_name=EVENT_PRODUCT_DELETE,
            source="miniapp",
            user_id=user_id,
            product_id=product_id,
        )
