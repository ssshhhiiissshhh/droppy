"""Добавление товара по ссылке/артикулу в тексте сообщения."""

from dataclasses import replace

from aiogram import F, Router
from aiogram.types import Message

from marketmon.bot.handlers.start import _ensure_user
from marketmon.bot.keyboards import product_added_keyboard
from marketmon.db.models import Subscription, User
from marketmon.db.session import get_session
from marketmon.services import products as products_svc
from marketmon.services import subscriptions as subs_svc
from marketmon.services.analytics import EVENT_PRODUCT_ADD, track_event
from marketmon.wb import WBClient, WBUnavailableError, extract_article_from_input
from marketmon.wb.parser import should_explain_unrecognized_product_input

router = Router(name="add_product")


@router.message(F.text)
async def handle_text(message: Message) -> None:
    text = message.text or ""
    article = extract_article_from_input(text)
    if not article:
        if should_explain_unrecognized_product_input(text):
            await message.reply(
                "Не смог распознать товар Wildberries. Пришли полную ссылку на товар "
                "или чистый артикул отдельным сообщением."
            )
        return

    # Регистрируем юзера, если ещё не было /start
    await _ensure_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        referred_by=None,
    )

    async with get_session() as session:
        existing_sub = await session.get(
            Subscription,
            {"user_id": message.from_user.id, "product_id": article},
        )
        if existing_sub:
            await message.reply("Этот товар уже в отслеживании. Управлять им можно через /list.")
            return

        if not await subs_svc.can_add_more(session, message.from_user.id):
            limit = await subs_svc.get_user_slot_limit(session, message.from_user.id)
            await message.reply(
                f"⚠️ Достигнут лимит ({limit} товаров). "
                f"Удали что-нибудь или пригласи друга — за каждого +5 слотов."
            )
            return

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

        product = await products_svc.upsert_product(session, card)

        # Берём дефолтный режим уведомлений из настроек юзера (any_drop если не задано)
        user_row = await session.get(User, message.from_user.id)
        default_notify = user_row.default_notify_on if user_row else "any_drop"
        if history:
            await products_svc.bulk_insert_history(session, product.wb_article, history)
        await products_svc.insert_current_price_snapshot(
            session,
            product.wb_article,
            card.price,
            card.in_stock,
        )

        # Создаём подписку с дефолтным правилом из настроек юзера
        sub = Subscription(
            user_id=message.from_user.id,
            product_id=product.wb_article,
            added_price=card.price or 0,
            notify_on=default_notify,
        )
        session.add(sub)
        await session.flush()
        await track_event(
            session,
            event_name=EVENT_PRODUCT_ADD,
            source="bot",
            user_id=message.from_user.id,
            product_id=product.wb_article,
            metadata={"price": sub.added_price},
        )

    price_str = f"{(card.price or 0) / 100:,.0f} ₽".replace(",", " ")
    await message.reply(
        f"✅ Добавил <b>{card.name}</b>\n"
        f"Сейчас: <b>{price_str}</b>\n"
        f"Слежу — пришлю уведомление, когда цена упадёт.\n\n"
        f"Дальше можно открыть карточку в Droppy, посмотреть весь список или сразу удалить товар.",
        reply_markup=product_added_keyboard(article),
    )
