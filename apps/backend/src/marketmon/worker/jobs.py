"""Периодические задачи: опрос цен и рассылка уведомлений."""

from datetime import UTC, datetime, timedelta
from html import escape

import structlog
from aiogram import Bot
from sqlalchemy import func, select

from marketmon.bot.keyboards import product_card_keyboard
from marketmon.config import settings
from marketmon.db.models import AlertLog, PriceHistory, Product, Subscription, User
from marketmon.db.session import get_session
from marketmon.ozon import OzonClient, OzonUnavailableError
from marketmon.services import products as products_svc
from marketmon.services.notifications import (
    AlertDecision,
    evaluate_price_change,
    evaluate_stock_return,
)
from marketmon.services.ozon_checks import consume_ozon_checks_for_product
from marketmon.wb import WBClient, WBUnavailableError

logger = structlog.get_logger(__name__)


def _wb_product_hydration_needs(product: Product, history_count: int) -> tuple[bool, bool]:
    """Whether a WB product still needs image verification and full history loading."""
    details = product.price_details or {}
    history_attempts = int(details.get("wb_history_hydration_attempts") or 0)
    needs_image = product.image_url is None or details.get("wb_image_verified") is False
    needs_history = (
        details.get("wb_history_hydrated") is False
        and history_attempts < settings.wb_hydration_max_history_attempts
    ) or (
        product.image_url is None
        and details.get("wb_history_hydrated") is not True
        and history_count <= 1
        and history_attempts < settings.wb_hydration_max_history_attempts
    )
    return needs_image, needs_history


async def _select_wb_hydration_candidates() -> list[tuple[int, int, bool, bool]]:
    """Pick a small batch of WB products missing image/history enrichment."""
    history_counts = (
        select(
            PriceHistory.product_id,
            func.count(PriceHistory.observed_at).label("history_count"),
        )
        .group_by(PriceHistory.product_id)
        .subquery()
    )
    overfetch_limit = max(settings.wb_hydration_batch_size * 20, settings.wb_hydration_batch_size)
    async with get_session() as session:
        rows = (
            await session.execute(
                select(
                    Product,
                    func.coalesce(history_counts.c.history_count, 0),
                )
                .outerjoin(history_counts, history_counts.c.product_id == Product.id)
                .where(Product.marketplace == "wildberries")
                .order_by(Product.created_at.desc())
                .limit(overfetch_limit)
            )
        ).all()

    candidates: list[tuple[int, int, bool, bool]] = []
    for product, history_count in rows:
        needs_image, needs_history = _wb_product_hydration_needs(product, int(history_count or 0))
        if not needs_image and not needs_history:
            continue
        candidates.append((product.id, int(product.external_id), needs_image, needs_history))
        if len(candidates) >= settings.wb_hydration_batch_size:
            break
    return candidates


async def hydrate_wb_products_job() -> None:
    """Backfill images and full WB price history for products added through fast paths."""
    candidates = await _select_wb_hydration_candidates()
    if not candidates:
        logger.debug("wb_hydration_no_candidates")
        return

    logger.info("wb_hydration_started", count=len(candidates))
    try:
        async with WBClient() as wb:
            for product_id, article, needs_image, needs_history in candidates:
                image_url = await wb.find_image_url(article) if needs_image else None
                history = await wb.fetch_price_history(article) if needs_history else []
                async with get_session() as session:
                    product = await session.get(Product, product_id)
                    if product is None:
                        continue
                    details = dict(product.price_details or {})
                    if needs_image and image_url:
                        product.image_url = image_url
                    elif needs_image and details.get("wb_image_verified") is False:
                        product.image_url = None
                    if needs_history and history:
                        await products_svc.bulk_insert_history(session, product.id, history)

                    if needs_image:
                        details["wb_image_verified"] = True
                    if needs_history:
                        history_attempts = int(details.get("wb_history_hydration_attempts") or 0)
                        if history:
                            details["wb_history_hydrated"] = True
                        else:
                            history_attempts += 1
                            details["wb_history_hydration_attempts"] = history_attempts
                            details["wb_history_hydrated"] = (
                                history_attempts >= settings.wb_hydration_max_history_attempts
                            )
                    product.price_details = details
    except WBUnavailableError as exc:
        logger.warning("wb_hydration_unavailable", error=str(exc))
        return

    logger.info("wb_hydration_done", count=len(candidates))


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


async def _next_history_observed_at(session, product_id: int, observed_at: datetime) -> datetime:
    """Pick a unique price_history timestamp for this product."""
    candidate = observed_at
    while (
        await session.execute(
            select(PriceHistory.observed_at)
            .where(
                PriceHistory.product_id == product_id,
                PriceHistory.observed_at == candidate,
            )
            .limit(1)
        )
    ).first() is not None:
        candidate += timedelta(microseconds=1)
    return candidate


def _fmt_price(kop: int) -> str:
    return f"{kop / 100:,.0f} ₽".replace(",", " ")


def _price_delta_line(current_price: int, added_price: int) -> str:
    """Relative price change from the user's subscription price."""
    if added_price <= 0:
        return ""

    diff = current_price - added_price
    pct = (abs(diff) * 100 + added_price // 2) // added_price
    if diff == 0:
        return "От цены добавления: без изменений"

    abs_diff_str = _fmt_price(abs(diff))
    if diff < 0:
        return f"От цены добавления: дешевле на <b>{abs_diff_str} (−{pct}%)</b>"
    return f"От цены добавления: дороже на <b>{abs_diff_str} (+{pct}%)</b>"


def _apply_pending_price_alert_state(sub: Subscription, decision: AlertDecision) -> None:
    if decision.next_max_price_since_alert is not None:
        sub.max_price_since_alert = decision.next_max_price_since_alert
    if decision.next_target_alert_armed is not None:
        sub.target_alert_armed = decision.next_target_alert_armed


def _mark_price_alert_sent(
    sub: Subscription,
    *,
    triggered_price: int,
    sent_at: datetime,
) -> None:
    sub.last_price_alert_price = triggered_price
    sub.last_price_alert_at = sent_at
    sub.max_price_since_alert = triggered_price
    if sub.notify_on == "below_target":
        sub.target_alert_armed = False


async def poll_prices_job(bot: Bot) -> None:
    """Poll enabled marketplace sources and update product state."""
    await _poll_wb_prices(bot)
    if settings.ozon_poll_enabled:
        await _poll_ozon_prices(bot)


async def _poll_wb_prices(bot: Bot) -> None:
    """Опросить N самых "старых" товаров WB и обновить их состояние.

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
                    .where(Product.marketplace == "wildberries")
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

    articles = [int(p.external_id) for p in stale]
    logger.info("poll_prices_started", count=len(articles))

    try:
        async with WBClient() as wb:
            cards = await wb.fetch_cards(articles)
    except WBUnavailableError as exc:
        logger.warning("poll_prices_wb_unavailable", error=str(exc))
        return

    cards_by_article = {c.article: c for c in cards}
    for product in stale:
        card = cards_by_article.get(int(product.external_id))
        if card is None:
            await _update_product_state(
                bot=bot,
                product=product,
                price=None,
                in_stock=False,
            )
            continue
        await _update_product_state(
            bot=bot,
            product=product,
            price=card.price,
            in_stock=card.in_stock,
        )

    logger.info("poll_prices_done", marketplace="wildberries", count=len(stale))


async def _poll_ozon_prices(bot: Bot) -> None:
    """Poll Ozon through ImPrice. Each SKU consumes one provider check."""
    async with get_session() as session:
        stale = (
            (
                await session.execute(
                    select(Product)
                    .join(Subscription, Subscription.product_id == Product.id)
                    .join(User, User.telegram_id == Subscription.user_id)
                    .where(
                        Product.marketplace == "ozon",
                        Subscription.paused.is_(False),
                        User.ozon_checks_balance > 0,
                    )
                    .distinct()
                    .order_by(Product.last_checked_at.asc().nulls_first())
                    .limit(settings.ozon_batch_size)
                )
            )
            .scalars()
            .all()
        )

    if not stale:
        logger.debug("poll_prices_no_products", marketplace="ozon")
        return

    skus = [p.external_id for p in stale]
    logger.info("poll_prices_started", marketplace="ozon", count=len(skus))
    try:
        async with OzonClient() as ozon:
            prices = await ozon.fetch_prices(skus)
    except OzonUnavailableError as exc:
        logger.warning("poll_prices_ozon_unavailable", error=str(exc))
        return

    prices_by_sku = {item.sku: item for item in prices}
    for product in stale:
        item = prices_by_sku.get(product.external_id)
        if item is None:
            continue
        await _update_product_state(
            bot=bot,
            product=product,
            price=item.price,
            in_stock=item.in_stock,
            bill_ozon_subscriptions=True,
        )

    logger.info("poll_prices_done", marketplace="ozon", count=len(stale))


async def _update_product_state(
    *,
    bot: Bot,
    product: Product,
    price: int | None,
    in_stock: bool,
    bill_ozon_subscriptions: bool = False,
) -> None:
    """Persist one marketplace snapshot and send relevant alerts."""
    now = datetime.now(UTC)

    old_price = product.last_price
    old_in_stock = product.last_in_stock

    # Запись в историю — если поменялось ИЛИ если за сутки не было ни одной точки
    price_changed = price is not None and price != old_price
    stock_changed = in_stock != old_in_stock

    async with get_session() as session:
        charged_user_ids: set[int] | None = None
        if bill_ozon_subscriptions:
            charged_user_ids = await consume_ozon_checks_for_product(session, product.id)
            if not charged_user_ids:
                return

        # Обновим товар
        db_product = await session.get(Product, product.id)
        if db_product is None:
            return
        # Сохраняем последнюю известную цену — не затираем None'ом при исчезновении.
        if price is not None:
            db_product.last_price = price
        db_product.last_in_stock = in_stock
        db_product.last_checked_at = now

        should_snapshot = price_changed or stock_changed
        if not should_snapshot and price is not None:
            # Точки за последние 24ч нет — пишем daily snapshot
            has_recent = await _has_history_point_within(
                session, product.id, now, timedelta(hours=24)
            )
            should_snapshot = not has_recent

        # price=None означает "товар исчез" — в историю такие точки не пишем,
        # иначе график получит ложный минимум.
        if should_snapshot and price is not None:
            session.add(
                PriceHistory(
                    product_id=product.id,
                    observed_at=await _next_history_observed_at(session, product.id, now),
                    price=price,
                    in_stock=in_stock,
                )
            )

        # Алерты — только при реальном изменении (не на daily snapshot)
        if price_changed or stock_changed:
            subscriptions_stmt = select(Subscription).where(
                Subscription.product_id == product.id,
                Subscription.paused.is_(False),
            )
            if charged_user_ids is not None:
                subscriptions_stmt = subscriptions_stmt.where(
                    Subscription.user_id.in_(charged_user_ids)
                )
            subs = (await session.execute(subscriptions_stmt)).scalars().all()

            # Грузим пользовательские настройки одним батчем
            user_ids = list({sub.user_id for sub in subs})
            user_prefs = {
                u.telegram_id: u
                for u in (await session.execute(select(User).where(User.telegram_id.in_(user_ids))))
                .scalars()
                .all()
            }

            for sub in subs:
                user = user_prefs.get(sub.user_id)
                # Глобально выключенные уведомления пропускаем целиком
                if user and not user.notifications_enabled:
                    continue

                decision = evaluate_price_change(sub, price, old_price)
                if not decision.should_send:
                    _apply_pending_price_alert_state(sub, decision)
                if not decision.should_send and stock_changed:
                    # Возврат в наличие — отдельный toggle у юзера
                    if user and not user.notify_back_in_stock:
                        continue
                    decision = evaluate_stock_return(sub, in_stock, old_in_stock)

                if decision.should_send:
                    sent = await _send_alert(
                        bot=bot,
                        session=session,
                        sub=sub,
                        product=db_product,
                        alert_type=decision.alert_type,
                        triggered_price=price or 0,
                        reason=decision.reason,
                        reference_price=decision.reference_price,
                    )
                    if sent and decision.alert_type == "price_drop" and price is not None:
                        _mark_price_alert_sent(sub, triggered_price=price, sent_at=now)


async def _send_alert(
    bot: Bot,
    session,
    sub: Subscription,
    product: Product,
    alert_type: str,
    triggered_price: int,
    reason: str = "",
    reference_price: int | None = None,
) -> bool:
    """Отправить уведомление + записать в alerts_log."""
    if alert_type == "price_drop":
        price_str = _fmt_price(triggered_price)
        lines = [f"📉 <b>{escape(product.name)}</b>"]
        if reason in {"new_low", "repeat_drop"} and reference_price is not None:
            verb = "стала ещё ниже" if reason == "new_low" else "снова снизилась"
            lines.append(f"Цена {verb}: <b>{_fmt_price(reference_price)}</b> → <b>{price_str}</b>")
        elif reason == "target_reached":
            lines.append(f"Цена достигла цели: <b>{price_str}</b>")
            if sub.target_price is not None:
                lines.append(f"Цель: <b>{_fmt_price(sub.target_price)}</b>")
        else:
            lines.append(f"Цена упала до <b>{price_str}</b>")
        delta_line = _price_delta_line(triggered_price, sub.added_price)
        if delta_line:
            lines.append(delta_line)
        text = "\n".join(lines)
    elif alert_type == "back_in_stock":
        text = f"✅ <b>{escape(product.name)}</b> снова в наличии"
    else:
        return False

    try:
        await bot.send_message(sub.user_id, text, reply_markup=product_card_keyboard(product.id))
    except Exception as exc:
        logger.warning("alert_send_failed", user_id=sub.user_id, error=str(exc))
        return False

    session.add(
        AlertLog(
            user_id=sub.user_id,
            product_id=product.id,
            alert_type=alert_type,
            triggered_price=triggered_price,
        )
    )
    return True
