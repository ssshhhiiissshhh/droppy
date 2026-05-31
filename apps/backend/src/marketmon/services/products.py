"""Бизнес-логика по товарам: создание из WB-данных, обновление, история."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.db.models import PriceHistory, Product
from marketmon.wb.client import CardInfo, PricePoint


async def upsert_product(session: AsyncSession, card: CardInfo) -> Product:
    """Создать или обновить запись о товаре по данным с card.wb.ru.

    image_url ставится один раз — при последующих обновлениях не затираем,
    если в новой карточке его нет (parse_card v4 API не отдаёт фотку).
    """
    now = datetime.now(UTC)
    stmt = insert(Product).values(
        wb_article=card.article,
        name=card.name,
        brand=card.brand,
        image_url=card.image_url,
        last_price=card.price,
        last_in_stock=card.in_stock,
        last_checked_at=now,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["wb_article"],
        set_={
            "name": card.name,
            "brand": card.brand,
            # COALESCE: новое значение, если не NULL; иначе оставляем старое из БД
            "image_url": func.coalesce(stmt.excluded.image_url, Product.image_url),
            "last_price": card.price,
            "last_in_stock": card.in_stock,
            "last_checked_at": now,
        },
    ).returning(Product)
    result = await session.execute(stmt)
    return result.scalar_one()


async def get_product(session: AsyncSession, article: int) -> Product | None:
    result = await session.execute(select(Product).where(Product.wb_article == article))
    return result.scalar_one_or_none()


async def bulk_insert_history(
    session: AsyncSession, product_id: int, points: list[PricePoint], in_stock: bool = True
) -> int:
    """Залить пачку точек истории. Дубликаты (одинаковый dt) игнорируем."""
    if not points:
        return 0

    rows = [
        {
            "product_id": product_id,
            "observed_at": datetime.fromtimestamp(p.timestamp_unix, tz=UTC),
            "price": p.price,
            "in_stock": in_stock,
        }
        for p in points
    ]
    stmt = (
        insert(PriceHistory)
        .values(rows)
        .on_conflict_do_nothing(index_elements=["product_id", "observed_at"])
    )
    result = await session.execute(stmt)
    return result.rowcount or 0


async def insert_current_price_snapshot(
    session: AsyncSession,
    product_id: int,
    price: int | None,
    in_stock: bool,
    observed_at: datetime | None = None,
) -> int:
    """Добавить в историю актуальную цену карточки WB, если она известна."""
    if price is None:
        return 0

    observed_at = observed_at or datetime.now(UTC)
    point = PricePoint(timestamp_unix=int(observed_at.timestamp()), price=price)
    return await bulk_insert_history(session, product_id, [point], in_stock=in_stock)
