"""Периодические задачи: опрос цен и рассылка уведомлений."""

from datetime import UTC, datetime, timedelta

import structlog
from aiogram import Bot
from sqlalchemy import select

from marketmon.config import settings
from marketmon.db.models import AlertLog, PriceHistory, Product, Subscription, User
from marketmon.db.session import get_session
from marketmon.services.notifications import (
    evaluate_price_change,
    evaluate_stock_return,
)
from marketmon.wb import WBClient, WBUnavailableError

logger = structlog.get_logger(__name__)


async def _has_history_point_within(
    session, product_id: int, now: datetime, window: timedelta
) -> bool:
    """Есть ли у товара точка истории за последние `window`?"""
    stmt = (
        select(PriceHistory.observed_at)
        .where(
            PriceHistory.product_id == product_id,
            PriceHistory.observed_at >= now - window,
        )
        .limit(1)
    )
    return (await session.execute(stmt)).first() is not None


async def poll_prices_job(bot: Bot) -> None:
    """Опросить N самых "старых" товаров на WB и обновить их состояние.

    Запись в price_history:
    - всегда при изменении цены или статуса наличия;
    - дополнительно — раз в сутки даже если цена не менялась, чтобы график за
      короткие периоды (7д) был содержательным. WB сам отдаёт точки раз в неделю,
      поэтому без daily-snapshot за стабильную неделю на графике 0 точек.

    Когда товар исчезает с WB (`card.price is None`):
    - не затираем Product.last_price (сохраняем последнюю известную цену);
    - не пишем точку в price_history (иначе на графике скачок в 0₽);
    - обновляем last_in_stock=False, чтобы карточка показывала "нет в наличии".
    """
    async with get_session() as session:
        stale = (
            (
                await session.execute(
                    select(Product)
                    .order_by(Product.last_checked_at.asc().nulls_first())
                    .limit(settings.wb_batch_size)
                )
            )
            .scalars()
            .all()
        )

    if not stale:
        logger.debug("poll_prices_no_products")
        return

    articles = [p.wb_article for p in stale]
    logger.info("poll_prices_started", count=len(articles))

    try:
        async with WBClient() as wb:
            cards = await wb.fetch_cards(articles)
    except WBUnavailableError as exc:
        logger.warning("poll_prices_wb_unavailable", error=str(exc))
        return

    cards_by_article = {c.article: c for c in cards}
    now = datetime.now(UTC)

    for product in stale:
        card = cards_by_article.get(product.wb_article)
        if card is None:
            continue

        old_price = product.last_price
        old_in_stock = product.last_in_stock

        # Запись в историю — если поменялось ИЛИ если за сутки не было ни одной точки
        price_changed = card.price is not None and card.price != old_price
        stock_changed = card.in_stock != old_in_stock

        async with get_session() as session:
            # Обновим товар
            db_product = await session.get(Product, product.wb_article)
            if db_product is None:
                continue
            # Сохраняем последнюю известную цену — не затираем None'ом при исчезновении.
            if card.price is not None:
                db_product.last_price = card.price
            db_product.last_in_stock = card.in_stock
            db_product.last_checked_at = now

            should_snapshot = price_changed or stock_changed
            if not should_snapshot and card.price is not None:
                # Точки за последние 24ч нет — пишем daily snapshot
                has_recent = await _has_history_point_within(
                    session, product.wb_article, now, timedelta(hours=24)
                )
                should_snapshot = not has_recent

            # price=None означает "товар исчез" — в историю такие точки не пишем,
            # иначе график получит ложный минимум.
            if should_snapshot and card.price is not None:
                session.add(
                    PriceHistory(
                        product_id=product.wb_article,
                        observed_at=now,
                        price=card.price,
                        in_stock=card.in_stock,
                    )
                )

            # Алерты — только при реальном изменении (не на daily snapshot)
            if price_changed or stock_changed:
                subs = (
                    (
                        await session.execute(
                            select(Subscription).where(
                                Subscription.product_id == product.wb_article,
                                Subscription.paused.is_(False),
                            )
                        )
                    )
                    .scalars()
                    .all()
                )

                # Грузим пользовательские настройки одним батчем
                user_ids = list({sub.user_id for sub in subs})
                user_prefs = {
                    u.telegram_id: u
                    for u in (
                        await session.execute(select(User).where(User.telegram_id.in_(user_ids)))
                    )
                    .scalars()
                    .all()
                }

                for sub in subs:
                    user = user_prefs.get(sub.user_id)
                    # Глобально выключенные уведомления пропускаем целиком
                    if user and not user.notifications_enabled:
                        continue

                    decision = evaluate_price_change(sub, card.price, old_price)
                    if not decision.should_send and stock_changed:
                        # Возврат в наличие — отдельный toggle у юзера
                        if user and not user.notify_back_in_stock:
                            continue
                        decision = evaluate_stock_return(sub, card.in_stock, old_in_stock)

                    if decision.should_send:
                        await _send_alert(
                            bot=bot,
                            session=session,
                            sub=sub,
                            product=db_product,
                            alert_type=decision.alert_type,
                            triggered_price=card.price or 0,
                        )

    logger.info("poll_prices_done", count=len(stale))


async def _send_alert(
    bot: Bot,
    session,
    sub: Subscription,
    product: Product,
    alert_type: str,
    triggered_price: int,
) -> None:
    """Отправить уведомление + записать в alerts_log."""
    if alert_type == "price_drop":
        price_str = f"{triggered_price / 100:,.0f} ₽".replace(",", " ")
        text = f"📉 <b>{product.name}</b>\nЦена упала до <b>{price_str}</b>"
    elif alert_type == "back_in_stock":
        text = f"✅ <b>{product.name}</b> снова в наличии"
    else:
        return

    try:
        await bot.send_message(sub.user_id, text)
    except Exception as exc:
        logger.warning("alert_send_failed", user_id=sub.user_id, error=str(exc))
        return

    session.add(
        AlertLog(
            user_id=sub.user_id,
            product_id=product.wb_article,
            alert_type=alert_type,
            triggered_price=triggered_price,
        )
    )
