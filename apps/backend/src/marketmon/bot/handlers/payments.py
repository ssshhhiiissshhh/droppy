"""Telegram Stars packages for paid Ozon price checks."""

import structlog
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LabeledPrice,
    Message,
    PreCheckoutQuery,
)
from sqlalchemy.dialects.postgresql import insert

from marketmon.bot.handlers.account import SUPPORT_EMAIL
from marketmon.config import settings
from marketmon.db.models import User
from marketmon.db.session import get_session
from marketmon.services.ozon_checks import (
    OZON_CHECK_PACKAGES,
    apply_stars_purchase,
    get_ozon_checks_balance,
)

log = structlog.get_logger("bot.payments")
router = Router(name="payments")

OZON_SHOP_CALLBACK = "ozon_shop"
OZON_BUY_CALLBACK_PREFIX = "ozon_buy:"


def _shop_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Условия покупки",
                    url=f"{settings.landing_url.rstrip('/')}/terms",
                )
            ],
            *[
                [
                    InlineKeyboardButton(
                        text=f"{package.checks} проверок — {package.stars} ⭐",
                        callback_data=f"{OZON_BUY_CALLBACK_PREFIX}{package.code}",
                    )
                ]
                for package in OZON_CHECK_PACKAGES.values()
            ],
        ]
    )


async def _ensure_user(user_id: int, username: str | None = None) -> None:
    async with get_session() as session:
        await session.execute(
            insert(User)
            .values(telegram_id=user_id, username=username)
            .on_conflict_do_nothing(index_elements=["telegram_id"])
        )


async def send_ozon_shop(
    message: Message,
    *,
    user_id: int | None = None,
    username: str | None = None,
) -> None:
    if user_id is None:
        user_id = message.from_user.id
        username = message.from_user.username
    await _ensure_user(user_id, username)
    async with get_session() as session:
        balance = await get_ozon_checks_balance(session, user_id)
    await message.answer(
        "<b>Проверки цен Ozon</b>\n\n"
        f"Баланс: <b>{balance}</b>.\n"
        "При добавлении Ozon-товара списывается одна проверка. Затем активный товар "
        "проверяется раз в сутки. Поставленный на паузу товар баланс не расходует.\n\n"
        "Нажимая кнопку покупки, ты подтверждаешь согласие с условиями сервиса.\n"
        "Выбери пакет дополнительных проверок:",
        reply_markup=_shop_keyboard(),
    )


@router.message(Command("ozon"))
async def cmd_ozon(message: Message) -> None:
    await send_ozon_shop(message)


@router.callback_query(F.data == OZON_SHOP_CALLBACK)
async def cb_ozon_shop(query: CallbackQuery) -> None:
    await query.answer()
    if query.message:
        await send_ozon_shop(
            query.message,
            user_id=query.from_user.id,
            username=query.from_user.username,
        )


@router.callback_query(F.data.startswith(OZON_BUY_CALLBACK_PREFIX))
async def cb_buy_ozon_checks(query: CallbackQuery) -> None:
    package_code = (query.data or "")[len(OZON_BUY_CALLBACK_PREFIX) :]
    package = OZON_CHECK_PACKAGES.get(package_code)
    if package is None:
        await query.answer("Пакет не найден", show_alert=True)
        return

    await query.answer()
    await query.bot.send_invoice(
        chat_id=query.from_user.id,
        title=f"{package.checks} проверок цен Ozon",
        description="Дополнительные проверки цен Ozon в Droppy",
        payload=package.code,
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label=f"{package.checks} проверок Ozon", amount=package.stars)],
    )


@router.pre_checkout_query()
async def answer_pre_checkout(query: PreCheckoutQuery) -> None:
    package = OZON_CHECK_PACKAGES.get(query.invoice_payload)
    valid = package is not None and query.currency == "XTR" and query.total_amount == package.stars
    await query.answer(
        ok=valid,
        error_message=None if valid else "Пакет изменился. Открой /ozon и выбери его заново.",
    )


@router.message(F.successful_payment)
async def successful_payment(message: Message) -> None:
    payment = message.successful_payment
    if payment is None:
        return
    package = OZON_CHECK_PACKAGES.get(payment.invoice_payload)
    if package is None or payment.currency != "XTR" or payment.total_amount != package.stars:
        log.warning(
            "ozon_purchase_invalid",
            user_id=message.from_user.id,
            payload=payment.invoice_payload,
            currency=payment.currency,
            amount=payment.total_amount,
        )
        await message.answer(
            "Платёж получен, но пакет не распознан. Напиши в поддержку: "
            f"<code>{SUPPORT_EMAIL}</code>."
        )
        return

    await _ensure_user(message.from_user.id, message.from_user.username)
    async with get_session() as session:
        credited = await apply_stars_purchase(
            session,
            user_id=message.from_user.id,
            package=package,
            telegram_payment_charge_id=payment.telegram_payment_charge_id,
            provider_payment_charge_id=payment.provider_payment_charge_id,
        )
        balance = await get_ozon_checks_balance(session, message.from_user.id)

    log.info(
        "ozon_purchase_processed",
        user_id=message.from_user.id,
        package=package.code,
        credited=credited,
    )
    if credited:
        await message.answer(
            f"✅ Начислил <b>{package.checks}</b> проверок Ozon.\nБаланс: <b>{balance}</b>."
        )
    else:
        await message.answer(f"Этот платёж уже учтён.\nБаланс: <b>{balance}</b>.")


@router.message(Command("paysupport"))
async def cmd_paysupport(message: Message) -> None:
    await message.answer(
        "По вопросам оплаты проверок Ozon и возвратов напиши на "
        f"<code>{SUPPORT_EMAIL}</code>. Укажи свой Telegram username и время платежа.\n\n"
        "Telegram и поддержка ботов не рассматривают покупки внутри Droppy."
    )


@router.message(Command("terms"))
async def cmd_terms(message: Message) -> None:
    await message.answer(
        "Условия использования и покупки цифровых услуг Droppy:\n"
        f"{settings.landing_url.rstrip('/')}/terms"
    )
