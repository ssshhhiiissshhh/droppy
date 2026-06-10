"""Добавление товара по ссылке/артикулу в тексте сообщения."""

from dataclasses import dataclass, replace
from html import escape

from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy import select

from marketmon.bot.handlers.start import _ensure_user
from marketmon.bot.keyboards import miniapp_button, product_added_keyboard
from marketmon.bot.rate_limit import allow_bot_action, maybe_reply_rate_limited
from marketmon.config import settings
from marketmon.db.models import Product, Subscription, User
from marketmon.db.session import get_session
from marketmon.marketplaces import (
    extract_ozon_short_url,
    extract_product_ref_from_input,
    should_explain_unrecognized_product_input,
)
from marketmon.ozon import (
    OzonClient,
    OzonShortLinkResolver,
    OzonShortLinkUnavailableError,
    OzonUnavailableError,
)
from marketmon.services import products as products_svc
from marketmon.services import subscriptions as subs_svc
from marketmon.services.analytics import EVENT_PRODUCT_ADD, track_event
from marketmon.services.ozon_checks import (
    activate_referral_bonus,
    consume_ozon_check,
    has_ozon_checks,
)
from marketmon.wb import WBClient, WBUnavailableError, image_url_for_article
from marketmon.wb.parser import extract_articles_from_input, extract_basket_share_id_from_input

router = Router(name="add_product")

BULK_WB_IMPORT_MAX_ARTICLES = 100


@dataclass(frozen=True, slots=True)
class BulkWbImportSummary:
    requested_count: int
    considered_count: int
    added_count: int
    already_tracked_count: int
    not_found_count: int
    skipped_limit_count: int
    skipped_cap_count: int
    slot_limit: int


def _format_bulk_wb_import_reply(summary: BulkWbImportSummary) -> str:
    if summary.added_count:
        lines = [
            f"✅ Добавил товаров: <b>{summary.added_count}</b>.",
            "Слежу — пришлю уведомления, когда цены упадут.",
        ]
    else:
        lines = ["Не добавил новые товары."]

    details: list[str] = []
    if summary.already_tracked_count:
        details.append(f"уже были в отслеживании: {summary.already_tracked_count}")
    if summary.not_found_count:
        details.append(f"не нашёл на Wildberries: {summary.not_found_count}")
    if summary.skipped_limit_count:
        details.append(
            f"не поместилось из-за лимита ({summary.slot_limit} товаров): "
            f"{summary.skipped_limit_count}"
        )
    if summary.skipped_cap_count:
        details.append(
            f"сверх лимита обработки за раз ({BULK_WB_IMPORT_MAX_ARTICLES} ссылок): "
            f"{summary.skipped_cap_count}"
        )
    if details:
        lines.append("")
        lines.append("Итог по списку: " + "; ".join(details) + ".")

    if summary.skipped_limit_count:
        lines.append("Чтобы добавить остальные, освободи слоты или пригласи друзей.")

    lines.append("")
    lines.append("Открой «Мои товары» в Droppy, чтобы настроить уведомления и целевые цены.")
    return "\n".join(lines)


def _format_wb_basket_share_unavailable_reply() -> str:
    return (
        "Вижу ссылку на расшаренную корзину Wildberries, но WB не отдаёт состав корзины "
        "серверному боту без браузерной проверки.\n\n"
        "Пока пришли список товаров из «Отслеживаемого» или просто несколько ссылок WB "
        "одним сообщением — добавлю их пачкой."
    )


async def _handle_wb_bulk_import(message: Message, user_id: int, articles: list[int]) -> None:
    requested_count = len(articles)
    considered_articles = articles[:BULK_WB_IMPORT_MAX_ARTICLES]
    skipped_cap_count = max(0, requested_count - len(considered_articles))

    # Регистрируем юзера, если ещё не было /start
    await _ensure_user(
        telegram_id=user_id,
        username=message.from_user.username if message.from_user else None,
        referred_by=None,
    )

    async with get_session() as session:
        external_ids = [str(article) for article in considered_articles]
        existing_products_result = await session.execute(
            select(Product).where(
                Product.marketplace == "wildberries",
                Product.external_id.in_(external_ids),
            )
        )
        existing_products = list(existing_products_result.scalars())
        existing_products_by_id = {product.id: product for product in existing_products}

        subscribed_product_ids: set[int] = set()
        if existing_products_by_id:
            subscribed_result = await session.execute(
                select(Subscription.product_id).where(
                    Subscription.user_id == user_id,
                    Subscription.product_id.in_(list(existing_products_by_id)),
                )
            )
            subscribed_product_ids = set(subscribed_result.scalars())

        already_tracked_articles = {
            int(product.external_id)
            for product_id, product in existing_products_by_id.items()
            if product_id in subscribed_product_ids
        }
        new_articles = [
            article for article in considered_articles if article not in already_tracked_articles
        ]

        slot_limit = await subs_svc.get_user_slot_limit(session, user_id)
        subscription_count = await subs_svc.get_user_subscription_count(session, user_id)
        free_slots = max(0, slot_limit - subscription_count)
        articles_to_add = new_articles[:free_slots]
        skipped_limit_count = max(0, len(new_articles) - len(articles_to_add))

        cards_by_article = {}
        if articles_to_add:
            try:
                async with WBClient() as wb:
                    cards = await wb.fetch_cards(articles_to_add)
            except WBUnavailableError:
                await message.reply(
                    "Wildberries временно не отвечает. Попробуй добавить список чуть позже."
                )
                return
            cards_by_article = {card.article: card for card in cards}

        not_found_count = len(articles_to_add) - len(cards_by_article)
        user_row = await session.get(User, user_id)
        default_notify = user_row.default_notify_on if user_row else "any_drop"
        added_subscriptions: list[tuple[Product, Subscription]] = []

        for article in articles_to_add:
            card = cards_by_article.get(article)
            if card is None:
                continue

            card = replace(card, image_url=image_url_for_article(article))
            product = await products_svc.upsert_product(
                session,
                card,
                marketplace="wildberries",
                external_id=str(article),
                canonical_url=f"https://www.wildberries.ru/catalog/{article}/detail.aspx",
                price_details={
                    "wb_image_verified": False,
                    "wb_history_hydrated": False,
                },
            )
            await products_svc.insert_current_price_snapshot(
                session,
                product.id,
                card.price,
                card.in_stock,
            )
            sub = Subscription(
                user_id=user_id,
                product_id=product.id,
                added_price=card.price or 0,
                notify_on=default_notify,
            )
            session.add(sub)
            added_subscriptions.append((product, sub))

        if added_subscriptions:
            await session.flush()
            await activate_referral_bonus(session, user_id)
            for product, sub in added_subscriptions:
                await track_event(
                    session,
                    event_name=EVENT_PRODUCT_ADD,
                    source="bot",
                    user_id=user_id,
                    product_id=product.id,
                    metadata={"price": sub.added_price, "bulk": True},
                )

    summary = BulkWbImportSummary(
        requested_count=requested_count,
        considered_count=len(considered_articles),
        added_count=len(added_subscriptions),
        already_tracked_count=len(already_tracked_articles),
        not_found_count=not_found_count,
        skipped_limit_count=skipped_limit_count,
        skipped_cap_count=skipped_cap_count,
        slot_limit=slot_limit,
    )
    await message.reply(
        _format_bulk_wb_import_reply(summary),
        reply_markup=miniapp_button("Открыть мои товары"),
    )


@router.message(F.text)
async def handle_text(message: Message) -> None:
    if message.from_user is None:
        return

    user_id = message.from_user.id
    if not await allow_bot_action(
        user_id=user_id,
        action="add_product_text",
        limit=settings.bot_add_product_rate_limit,
        window_seconds=settings.bot_add_product_rate_window_seconds,
    ):
        await maybe_reply_rate_limited(message)
        return

    text = message.text or ""
    wb_articles = extract_articles_from_input(text)
    if len(wb_articles) > 1:
        await _handle_wb_bulk_import(message, user_id, wb_articles)
        return

    if extract_basket_share_id_from_input(text):
        await message.reply(_format_wb_basket_share_unavailable_reply())
        return

    ref = extract_product_ref_from_input(text)
    if not ref and extract_ozon_short_url(text):
        try:
            async with OzonShortLinkResolver() as resolver:
                ref = await resolver.resolve(text)
        except OzonShortLinkUnavailableError:
            await message.reply(
                "Не получилось открыть короткую ссылку Ozon. Попробуй прислать её ещё раз "
                "или отправь полную ссылку на товар."
            )
            return
    if not ref:
        if should_explain_unrecognized_product_input(text):
            await message.reply(
                "Не смог распознать товар. Пришли полную ссылку Wildberries или Ozon. "
                "Для Wildberries также можно прислать чистый артикул отдельным сообщением."
            )
        return
    # Регистрируем юзера, если ещё не было /start
    await _ensure_user(
        telegram_id=user_id,
        username=message.from_user.username,
        referred_by=None,
    )

    async with get_session() as session:
        existing_product = await session.scalar(
            select(Product).where(
                Product.marketplace == ref.marketplace,
                Product.external_id == ref.external_id,
            )
        )
        existing_sub = (
            await session.get(
                Subscription,
                {"user_id": user_id, "product_id": existing_product.id},
            )
            if existing_product is not None
            else None
        )
        if existing_sub:
            await products_svc.update_ozon_placeholder_name(
                session,
                product=existing_product,
                name_hint=ref.name_hint,
            )
            await message.reply("Этот товар уже в отслеживании. Управлять им можно через /list.")
            return

        if not await subs_svc.can_add_more(session, user_id):
            limit = await subs_svc.get_user_slot_limit(session, user_id)
            await message.reply(
                f"⚠️ Достигнут лимит ({limit} товаров). "
                f"Удали что-нибудь или пригласи друга — за каждого +5 слотов."
            )
            return

        if ref.marketplace == "wildberries":
            article = int(ref.external_id)
            try:
                async with WBClient() as wb:
                    cards = await wb.fetch_cards([article])
                    if not cards:
                        await message.reply("Товар не найден на Wildberries.")
                        return

                    # Подтягиваем фотку — отдельным HEAD-сканом, потому что v4 API её не отдаёт.
                    # Угаданный basket из таблицы пробуем первым, потом ±5 соседних.
                    image_url = await wb.find_image_url(article)
                    card = replace(cards[0], image_url=image_url)

                    history = await wb.fetch_price_history(article)
            except WBUnavailableError:
                await message.reply(
                    "Wildberries временно не отвечает. Попробуй добавить товар чуть позже."
                )
                return

            product = await products_svc.upsert_product(
                session,
                card,
                marketplace=ref.marketplace,
                external_id=ref.external_id,
                canonical_url=ref.canonical_url,
            )
            if history:
                await products_svc.bulk_insert_history(session, product.id, history)
            price = card.price
            in_stock = card.in_stock
        else:
            if not await has_ozon_checks(session, user_id):
                await message.reply(
                    "Закончились проверки цен Ozon. Открой /ozon, чтобы пополнить баланс."
                )
                return
            try:
                async with OzonClient() as ozon:
                    prices = await ozon.fetch_prices([ref.external_id])
            except OzonUnavailableError:
                await message.reply(
                    "Источник цен Ozon временно не отвечает. Попробуй добавить товар чуть позже."
                )
                return
            item = prices[0] if prices else None
            if item is None or item.price is None:
                await message.reply("Не получилось получить цену товара на Ozon.")
                return
            if not await consume_ozon_check(session, user_id):
                await message.reply(
                    "Закончились проверки цен Ozon. Открой /ozon, чтобы пополнить баланс."
                )
                return
            product = await products_svc.upsert_ozon_product(
                session,
                sku=ref.external_id,
                canonical_url=ref.canonical_url,
                name_hint=ref.name_hint,
                title=item.title,
                image_url=item.image_url,
                price_details=item.price_details,
                price=item.price,
                in_stock=item.in_stock,
            )
            price = item.price
            in_stock = item.in_stock

        # Берём дефолтный режим уведомлений из настроек юзера (any_drop если не задано)
        user_row = await session.get(User, user_id)
        default_notify = user_row.default_notify_on if user_row else "any_drop"
        await products_svc.insert_current_price_snapshot(
            session,
            product.id,
            price,
            in_stock,
        )

        # Создаём подписку с дефолтным правилом из настроек юзера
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
            source="bot",
            user_id=user_id,
            product_id=product.id,
            metadata={"price": sub.added_price},
        )

    price_str = f"{(price or 0) / 100:,.0f} ₽".replace(",", " ")
    await message.reply(
        f"✅ Добавил <b>{escape(product.name)}</b>\n"
        f"Сейчас: <b>{price_str}</b>\n"
        f"Слежу — пришлю уведомление, когда цена упадёт.\n\n"
        f"Дальше можно открыть карточку в Droppy, посмотреть весь список или сразу удалить товар.",
        reply_markup=product_added_keyboard(product.id),
    )
