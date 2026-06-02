"""Privacy/terms commands and account deletion flow."""

import structlog
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from marketmon.config import settings
from marketmon.db.session import get_session
from marketmon.services.analytics import EVENT_ACCOUNT_DELETE, track_event
from marketmon.services.users import delete_user_account

log = structlog.get_logger("bot.account")
router = Router(name="account")

SUPPORT_EMAIL = "droppy.app@yandex.com"
DELETE_ACCOUNT_CONFIRM = "account_delete:confirm"
DELETE_ACCOUNT_CANCEL = "account_delete:cancel"


def _landing_url(path: str) -> str:
    return f"{settings.landing_url.rstrip('/')}/{path.lstrip('/')}"


def _privacy_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Privacy", url=_landing_url("/privacy")),
                InlineKeyboardButton(text="Terms", url=_landing_url("/terms")),
            ]
        ]
    )


def _delete_confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Да, удалить мои данные",
                    callback_data=DELETE_ACCOUNT_CONFIRM,
                )
            ],
            [InlineKeyboardButton(text="Отмена", callback_data=DELETE_ACCOUNT_CANCEL)],
        ]
    )


@router.message(Command("privacy"))
async def cmd_privacy(message: Message) -> None:
    await message.answer(
        "<b>Данные и правила Droppy</b>\n\n"
        "Droppy хранит Telegram ID, username если он есть, список отслеживаемых товаров, "
        "настройки уведомлений, реферальные данные, баланс проверок Ozon, журнал покупок "
        "пакетов и технические логи уведомлений.\n\n"
        "Мы не запрашиваем доступ к аккаунтам маркетплейсов и не видим заказы. "
        "Оплата пакетов обрабатывается Telegram Stars. "
        "Полные тексты политики и условий доступны по кнопкам ниже.\n\n"
        f"По вопросам поддержки: <code>{SUPPORT_EMAIL}</code>.\n"
        "Удалить профиль, подписки и персональные логи можно командой /delete_me.",
        reply_markup=_privacy_keyboard(),
    )


@router.message(Command("support"))
async def cmd_support(message: Message) -> None:
    await message.answer(
        "Обычные сообщения бот сейчас не обрабатывает.\n\n"
        f"По вопросам поддержки, условий и данных пиши на <code>{SUPPORT_EMAIL}</code>."
    )


@router.message(Command("delete_me"))
async def cmd_delete_me(message: Message) -> None:
    await message.answer(
        "<b>Удалить данные Droppy?</b>\n\n"
        "Удалю твой профиль, подписки, настройки уведомлений и персональные логи алертов. "
        "Общая история цен товаров останется без привязки к тебе, потому что она нужна "
        "для графиков и не содержит Telegram-данных.",
        reply_markup=_delete_confirm_keyboard(),
    )


@router.callback_query(F.data == DELETE_ACCOUNT_CANCEL)
async def cb_delete_cancel(query: CallbackQuery) -> None:
    await query.answer("Ок, ничего не удалял")
    if query.message:
        await query.message.edit_text("Ок, ничего не удалял. Профиль и подписки остались как были.")


@router.callback_query(F.data == DELETE_ACCOUNT_CONFIRM)
async def cb_delete_confirm(query: CallbackQuery) -> None:
    if not query.message:
        await query.answer()
        return

    async with get_session() as session:
        result = await delete_user_account(session, query.from_user.id)
        await track_event(session, event_name=EVENT_ACCOUNT_DELETE, source="bot")

    log.info(
        "account_deleted",
        user=query.from_user.id,
        user_deleted=result.user_deleted,
        subscriptions_deleted=result.subscriptions_deleted,
        alerts_deleted=result.alerts_deleted,
        referrals_cleared=result.referrals_cleared,
    )

    await query.answer("Готово")
    if result.user_deleted or result.subscriptions_deleted or result.alerts_deleted:
        await query.message.edit_text(
            "Готово. Удалил профиль, подписки, настройки и персональные логи уведомлений."
        )
    else:
        await query.message.edit_text("Активного профиля Droppy не нашёл. Удалять было нечего.")
