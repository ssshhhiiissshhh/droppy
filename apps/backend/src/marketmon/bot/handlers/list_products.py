"""/list — показать подписки, удалить через inline-кнопку."""

import structlog
from aiogram import F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from marketmon.bot.rendering import (
    SubscriptionView,
    render_subscription_list,
    short_name_for_button,
)
from marketmon.db.session import get_session
from marketmon.services import subscriptions as subs_svc

log = structlog.get_logger("bot.list")
router = Router(name="list_products")

DELETE_PREFIX = "del:"
MANAGE_HELP = (
    "Укажи артикул товара:\n"
    "• <code>/delete 123456</code> — удалить\n"
    "• <code>/pause 123456</code> — поставить на паузу\n"
    "• <code>/resume 123456</code> — снова включить уведомления"
)


def _build_keyboard(views: list[SubscriptionView]) -> InlineKeyboardMarkup | None:
    """По кнопке ❌ под каждым товаром. Никнем по 2 в ряд если меньше 6 — иначе по 1."""
    if not views:
        return None
    rows: list[list[InlineKeyboardButton]] = []
    for i, v in enumerate(views, start=1):
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"❌ {i}. {short_name_for_button(v.name)}",
                    callback_data=f"{DELETE_PREFIX}{v.article}",
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _load_views(telegram_id: int) -> list[SubscriptionView]:
    async with get_session() as session:
        pairs = await subs_svc.list_user_subscriptions(session, telegram_id)
    return [
        SubscriptionView(
            article=p.wb_article,
            name=p.name,
            current_price=p.last_price,
            added_price=s.added_price,
            in_stock=bool(p.last_in_stock),
        )
        for s, p in pairs
    ]


@router.message(Command("list"))
async def cmd_list(message: Message) -> None:
    views = await _load_views(message.from_user.id)
    text = render_subscription_list(views)
    await message.answer(text, reply_markup=_build_keyboard(views))


def _article_from_command(command: CommandObject) -> int | None:
    if not command.args:
        return None
    try:
        return int(command.args.strip())
    except ValueError:
        return None


@router.message(Command("delete"))
async def cmd_delete(message: Message, command: CommandObject) -> None:
    article = _article_from_command(command)
    if article is None:
        await message.answer(MANAGE_HELP)
        return

    async with get_session() as session:
        deleted = await subs_svc.delete_subscription(session, message.from_user.id, article)

    if deleted:
        await message.answer("✅ Удалил товар из отслеживания.")
    else:
        await message.answer("Не нашёл такой товар в твоих подписках. Проверь /list.")


@router.message(Command("pause"))
async def cmd_pause(message: Message, command: CommandObject) -> None:
    article = _article_from_command(command)
    if article is None:
        await message.answer(MANAGE_HELP)
        return

    async with get_session() as session:
        updated = await subs_svc.set_subscription_paused(
            session, message.from_user.id, article, True
        )

    if updated:
        await message.answer("⏸ Поставил товар на паузу. Уведомления по нему не придут.")
    else:
        await message.answer("Не нашёл такой товар в твоих подписках. Проверь /list.")


@router.message(Command("resume"))
async def cmd_resume(message: Message, command: CommandObject) -> None:
    article = _article_from_command(command)
    if article is None:
        await message.answer(MANAGE_HELP)
        return

    async with get_session() as session:
        updated = await subs_svc.set_subscription_paused(
            session, message.from_user.id, article, False
        )

    if updated:
        await message.answer("▶️ Снова слежу за товаром.")
    else:
        await message.answer("Не нашёл такой товар в твоих подписках. Проверь /list.")


@router.callback_query(F.data.startswith(DELETE_PREFIX))
async def cb_delete(query: CallbackQuery) -> None:
    if not query.data or not query.message:
        await query.answer()
        return

    try:
        article = int(query.data[len(DELETE_PREFIX) :])
    except ValueError:
        await query.answer("Некорректный товар", show_alert=True)
        return

    async with get_session() as session:
        deleted = await subs_svc.delete_subscription(session, query.from_user.id, article)

    if not deleted:
        await query.answer("Уже удалено", show_alert=False)
    else:
        log.info("subscription_deleted", user=query.from_user.id, article=article)
        await query.answer("✅ Удалил")

    # В любом случае перерисуем список — даже если повторное нажатие, синхронизируем UI с БД
    views = await _load_views(query.from_user.id)
    text = render_subscription_list(views)
    try:
        await query.message.edit_text(text, reply_markup=_build_keyboard(views))
    except Exception as exc:
        # Например, сообщение слишком старое и edit запрещён — не критично
        log.warning("list_edit_failed", error=str(exc))
