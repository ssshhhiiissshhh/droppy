"""Dev-утилита: посмотреть состояние БД, дёрнуть poll вручную, симулировать падение цены.

Использование:
    uv run python -m scripts.devtools dump
    uv run python -m scripts.devtools poll
    uv run python -m scripts.devtools drop <article> [percent]   # симулирует падение
    uv run python -m scripts.devtools backfill-images   # подтянуть фотки для всех товаров без image_url

Запускать из apps/backend (там лежит .env и pyproject).
"""

import asyncio
import sys

from sqlalchemy import select

from marketmon.bot.main import create_bot
from marketmon.db.models import AlertLog, PriceHistory, Product, Subscription, User
from marketmon.db.session import get_session
from marketmon.logging import setup_logging
from marketmon.wb import WBClient
from marketmon.worker.jobs import poll_prices_job


def _fmt_price(kop: int | None) -> str:
    if kop is None:
        return "—"
    return f"{kop / 100:,.0f} ₽".replace(",", " ")


async def cmd_dump() -> None:
    """Распечатать пользователей, товары, подписки, последние записи истории и алерты."""
    async with get_session() as session:
        users = (await session.execute(select(User).order_by(User.created_at))).scalars().all()
        products = (
            (await session.execute(select(Product).order_by(Product.created_at))).scalars().all()
        )
        subs = (await session.execute(select(Subscription))).scalars().all()
        history = (
            (
                await session.execute(
                    select(PriceHistory).order_by(PriceHistory.observed_at.desc()).limit(20)
                )
            )
            .scalars()
            .all()
        )
        alerts = (
            (await session.execute(select(AlertLog).order_by(AlertLog.sent_at.desc()).limit(10)))
            .scalars()
            .all()
        )

    print(f"\n=== Users ({len(users)}) ===")
    for u in users:
        print(
            f"  tg={u.telegram_id}  @{u.username or '—'}  "
            f"slot_bonus={u.slot_bonus}  referred_by={u.referred_by}  "
            f"created={u.created_at:%Y-%m-%d %H:%M}"
        )

    print(f"\n=== Products ({len(products)}) ===")
    for p in products:
        print(
            f"  {p.wb_article}  {p.name[:50]!r}  brand={p.brand}  "
            f"last_price={_fmt_price(p.last_price)}  in_stock={p.last_in_stock}  "
            f"last_checked={p.last_checked_at}"
        )

    print(f"\n=== Subscriptions ({len(subs)}) ===")
    for s in subs:
        print(
            f"  user={s.user_id}  product={s.product_id}  "
            f"added@{_fmt_price(s.added_price)}  target={_fmt_price(s.target_price)}  "
            f"notify_on={s.notify_on}  paused={s.paused}"
        )

    print("\n=== Price history (last 20) ===")
    for h in history:
        print(
            f"  product={h.product_id}  {h.observed_at:%Y-%m-%d %H:%M}  "
            f"{_fmt_price(h.price)}  in_stock={h.in_stock}"
        )

    print("\n=== Alerts log (last 10) ===")
    for a in alerts:
        print(
            f"  #{a.id}  user={a.user_id}  product={a.product_id}  "
            f"type={a.alert_type}  @{_fmt_price(a.triggered_price)}  "
            f"sent={a.sent_at:%Y-%m-%d %H:%M}"
        )
    print()


async def cmd_poll() -> None:
    """Дёрнуть poll_prices_job один раз (минуя шедулер)."""
    setup_logging()
    bot = create_bot()
    try:
        await poll_prices_job(bot)
    finally:
        await bot.session.close()


async def cmd_drop(article: int, percent: int = 30) -> None:
    """Симулировать падение цены: искусственно поднять products.last_price.

    После этого poll увидит, что на WB цена "упала" на percent% и пошлёт алерт.
    """
    async with get_session() as session:
        product = await session.get(Product, article)
        if product is None:
            print(f"❌ Товар {article} не найден в БД")
            return
        if product.last_price is None:
            print(f"❌ У товара {article} нет last_price — добавь его сначала через бота")
            return

        old = product.last_price
        # Поднимаем last_price так, чтобы текущая цена WB была на percent% ниже
        # Например, current=1000, percent=30 → last_price=1000/(1-0.3)≈1428
        product.last_price = int(old / (1 - percent / 100))
        print(
            f"✅ {product.name[:50]!r}:\n"
            f"   last_price: {_fmt_price(old)} → {_fmt_price(product.last_price)}\n"
            f"   при следующем poll бот увидит {percent}% падение"
        )


async def cmd_backfill_images() -> None:
    """Подтянуть image_url для всех товаров где он пуст."""
    async with get_session() as session:
        products_without_image = (
            (await session.execute(select(Product).where(Product.image_url.is_(None))))
            .scalars()
            .all()
        )

    if not products_without_image:
        print("✅ У всех товаров уже есть image_url")
        return

    print(f"Подтягиваю фотки для {len(products_without_image)} товаров...")
    async with WBClient() as wb:
        for product in products_without_image:
            url = await wb.find_image_url(product.wb_article)
            if url:
                async with get_session() as session:
                    db_product = await session.get(Product, product.wb_article)
                    if db_product is not None:
                        db_product.image_url = url
                print(f"  ✓ {product.wb_article} {product.name[:40]!r} → {url[:80]}")
            else:
                print(f"  ✗ {product.wb_article} {product.name[:40]!r} — basket не угадан")


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "dump":
        asyncio.run(cmd_dump())
    elif cmd == "poll":
        asyncio.run(cmd_poll())
    elif cmd == "drop":
        if len(sys.argv) < 3:
            print("Usage: drop <article> [percent]")
            sys.exit(1)
        article = int(sys.argv[2])
        percent = int(sys.argv[3]) if len(sys.argv) > 3 else 30
        asyncio.run(cmd_drop(article, percent))
    elif cmd == "backfill-images":
        asyncio.run(cmd_backfill_images())
    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
