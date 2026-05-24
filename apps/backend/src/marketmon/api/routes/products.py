"""Эндпоинты по товарам и истории цен."""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.api.deps import CurrentUserId, DBSession
from marketmon.db.models import PriceHistory, Product, Subscription

router = APIRouter(prefix="/products", tags=["products"])


class ProductSummary(BaseModel):
    article: int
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


@router.get("/{article}", response_model=ProductSummary)
async def get_product(
    article: int,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> ProductSummary:
    stmt = (
        select(Product, Subscription)
        .join(Subscription, Subscription.product_id == Product.wb_article)
        .where(Product.wb_article == article, Subscription.user_id == user_id)
    )
    row = (await session.execute(stmt)).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not tracked by user")

    product, sub = row
    return ProductSummary(
        article=product.wb_article,
        name=product.name,
        brand=product.brand,
        image_url=product.image_url,
        last_price=product.last_price,
        last_in_stock=product.last_in_stock,
        target_price=sub.target_price,
        added_price=sub.added_price,
    )


@router.get("/{article}/history", response_model=list[PricePointResp])
async def get_product_history(
    article: int,
    range_days: int = 90,
    user_id: int = CurrentUserId,
    session: AsyncSession = DBSession,
) -> list[PricePointResp]:
    # Проверка прав: юзер должен отслеживать товар
    own = await session.scalar(
        select(Subscription).where(
            Subscription.user_id == user_id,
            Subscription.product_id == article,
        )
    )
    if own is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not tracked by user")

    since = datetime.now(UTC) - timedelta(days=max(1, range_days))
    stmt = (
        select(PriceHistory)
        .where(
            PriceHistory.product_id == article,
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
