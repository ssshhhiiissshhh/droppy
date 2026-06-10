"""Бизнес-логика по товарам: создание, обновление, история."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.db.models import PriceHistory, Product
from marketmon.wb.client import CardInfo, PricePoint


async def upsert_product(
    session: AsyncSession,
    card: CardInfo,
    *,
    marketplace: str = "wildberries",
    external_id: str | None = None,
    canonical_url: str | None = None,
    price_details: dict | None = None,
) -> Product:
    """Создать или обновить запись о товаре по данным маркетплейса.

    image_url ставится один раз — при последующих обновлениях не затираем,
    если в новой карточке его нет (parse_card v4 API не отдаёт фотку).
    """
    now = datetime.now(UTC)
    external_id = external_id or str(card.article)
    if canonical_url is None and marketplace == "wildberries":
        canonical_url = f"https://www.wildberries.ru/catalog/{external_id}/detail.aspx"
    stmt = insert(Product).values(
        marketplace=marketplace,
        external_id=external_id,
        canonical_url=canonical_url,
        price_details=price_details or {},
        name=card.name,
        brand=card.brand,
        image_url=card.image_url,
        last_price=card.price,
        last_in_stock=card.in_stock,
        last_checked_at=now,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["marketplace", "external_id"],
        set_={
            "canonical_url": func.coalesce(stmt.excluded.canonical_url, Product.canonical_url),
            "price_details": stmt.excluded.price_details,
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


async def upsert_ozon_product(
    session: AsyncSession,
    *,
    sku: str,
    canonical_url: str,
    name_hint: str | None = None,
    title: str | None = None,
    image_url: str | None = None,
    price_details: dict | None = None,
    price: int | None,
    in_stock: bool,
) -> Product:
    """Create or refresh an Ozon product from the selected price source."""
    now = datetime.now(UTC)
    name = normalize_ozon_name_hint(title or name_hint, sku)
    stmt = insert(Product).values(
        marketplace="ozon",
        external_id=sku,
        canonical_url=canonical_url,
        price_details=price_details or {"source": "unknown"},
        name=name,
        brand=None,
        image_url=image_url,
        last_price=price,
        last_in_stock=in_stock,
        last_checked_at=now,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["marketplace", "external_id"],
        set_={
            "canonical_url": stmt.excluded.canonical_url,
            "price_details": stmt.excluded.price_details,
            "name": stmt.excluded.name if title or name_hint else Product.name,
            "image_url": func.coalesce(stmt.excluded.image_url, Product.image_url),
            "last_price": func.coalesce(stmt.excluded.last_price, Product.last_price),
            "last_in_stock": in_stock,
            "last_checked_at": now,
        },
    ).returning(Product)
    result = await session.execute(stmt)
    return result.scalar_one()


def normalize_ozon_name_hint(name_hint: str | None, sku: str) -> str:
    """Keep share-sheet titles readable and bounded before storing them."""
    normalized = " ".join((name_hint or "").split())
    return normalized[:300] or f"Ozon товар {sku}"


async def update_ozon_placeholder_name(
    session: AsyncSession,
    *,
    product: Product,
    name_hint: str | None,
) -> bool:
    """Upgrade an old SKU-only title when the user sends a richer Ozon URL."""
    if product.marketplace != "ozon" or not product.name.startswith("Ozon товар "):
        return False
    name = normalize_ozon_name_hint(name_hint, product.external_id)
    if name == product.name:
        return False
    product.name = name
    await session.flush()
    return True


async def get_product(session: AsyncSession, product_id: int) -> Product | None:
    result = await session.execute(select(Product).where(Product.id == product_id))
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
    """Добавить в историю актуальную цену карточки, если она известна."""
    if price is None:
        return 0

    observed_at = observed_at or datetime.now(UTC)
    point = PricePoint(timestamp_unix=int(observed_at.timestamp()), price=price)
    return await bulk_insert_history(session, product_id, [point], in_stock=in_stock)
