"""Эндпоинты по товарам и истории цен."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.api.deps import CurrentUserId, DBSession
from marketmon.api.rate_limit import enforce_user_rate_limit
from marketmon.config import settings
from marketmon.db.models import PriceHistory, Product, Subscription

router = APIRouter(prefix="/products", tags=["products"])


class ProductSummary(BaseModel):
    id: int
    article: int | None  # Deprecated: remove after old Mini App builds age out.
    marketplace: str
    external_id: str
    canonical_url: str | None
    name: str
    brand: str | None
    image_url: str | None
    last_price: int | None  # копейки
    last_in_stock: bool | None
    target_price: int | None
    added_price: int


class PricePointResp(BaseModel):
    observed_at: datetime
    price: int
    in_stock: bool


@router.get("/{product_id}", response_model=ProductSummary)
async def get_product(
    product_id: int,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> ProductSummary:
    stmt = (
        select(Product, Subscription)
        .join(Subscription, Subscription.product_id == Product.id)
        .where(Product.id == product_id, Subscription.user_id == user_id)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not tracked by user")

    product, sub = row
    return ProductSummary(
        id=product.id,
        article=int(product.external_id) if product.marketplace == "wildberries" else None,
        marketplace=product.marketplace,
        external_id=product.external_id,
        canonical_url=product.canonical_url,
        name=product.name,
        brand=product.brand,
        image_url=product.image_url,
        last_price=product.last_price,
        last_in_stock=product.last_in_stock,
        target_price=sub.target_price,
        added_price=sub.added_price,
    )


@router.get("/{product_id}/history", response_model=list[PricePointResp])
async def get_product_history(
    product_id: int,
    range_days: int = 90,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> list[PricePointResp]:
    await enforce_user_rate_limit(
        user_id=user_id,
        action="product_history",
        limit=settings.api_product_history_rate_limit,
        window_seconds=settings.api_product_history_rate_window_seconds,
    )

    # Проверка прав: юзер должен отслеживать товар
    own = await session.scalar(
        select(Subscription).where(
            Subscription.user_id == user_id,
            Subscription.product_id == product_id,
        )
    )
    if own is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not tracked by user")

    bounded_range_days = min(max(1, range_days), 365)
    since = datetime.now(UTC) - timedelta(days=bounded_range_days)
    stmt = (
        select(PriceHistory)
        .where(
            PriceHistory.product_id == product_id,
            PriceHistory.observed_at >= since,
            # price=0 - шум от старой логики (когда товар исчезал, в историю писался ноль).
            # На графике такие точки выглядят как ложный скачок до нуля.
            PriceHistory.price > 0,
        )
        .order_by(PriceHistory.observed_at.asc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        PricePointResp(observed_at=r.observed_at, price=r.price, in_stock=r.in_stock) for r in rows
    ]
