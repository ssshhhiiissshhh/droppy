"""/start — онбординг + обработка реферального параметра."""

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message
from sqlalchemy.dialects.postgresql import insert

from marketmon.bot.keyboards import main_menu_keyboard
from marketmon.db.models import User
from marketmon.db.session import get_session
from marketmon.services.analytics import EVENT_BOT_START, track_event
from marketmon.services.referrals import parse_start_param

router = Router(name="start")


WELCOME_TEXT = (
    "👋 Привет! Я Droppy — слежу за ценами на Wildberries и Ozon.\n\n"
    "Пришли ссылку на товар. Для Wildberries также подойдёт чистый артикул.\n\n"
    "Канал с обновлениями и находками: https://t.me/DROPPY_WB_OZON\n\n"
    "Команды:\n"
    "• /list — твои подписки\n"
    "• /ozon — баланс и пакеты проверок Ozon\n"
    "• /delete 123456 — удалить товар\n"
    "• /privacy — данные и правила\n"
    "• /support — поддержка\n"
    "• /help — что я умею"
)


@router.message(CommandStart(deep_link=True))
async def cmd_start_with_param(message: Message, command: CommandObject) -> None:
    if command.args == "ozon":
        from marketmon.bot.handlers.payments import send_ozon_shop

        await send_ozon_shop(message)
        return

    parsed = parse_start_param(command.args)
    referrer_id = parsed["referrer_id"]

    await _ensure_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        referred_by=referrer_id,
    )
    async with get_session() as session:
        await track_event(
            session,
            event_name=EVENT_BOT_START,
            source="bot",
            user_id=message.from_user.id,
            product_id=parsed["article"],
            metadata={
                "kind": "deep_link",
                "has_referrer": referrer_id is not None,
                "has_shared_product": parsed["article"] is not None,
            },
        )

    extra = ""
    if referrer_id:
        extra = "\n\n✨ Тебя пригласил друг — спасибо ему за это!"

    await message.answer(WELCOME_TEXT + extra, reply_markup=main_menu_keyboard())


@router.message(CommandStart())
async def cmd_start_plain(message: Message) -> None:
    await _ensure_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        referred_by=None,
    )
    async with get_session() as session:
        await track_event(
            session,
            event_name=EVENT_BOT_START,
            source="bot",
            user_id=message.from_user.id,
            metadata={"kind": "plain"},
        )
    await message.answer(WELCOME_TEXT, reply_markup=main_menu_keyboard())


async def _ensure_user(telegram_id: int, username: str | None, referred_by: int | None) -> None:
    """Создать пользователя, если ещё нет. Reflerrer пишется только при первой регистрации."""
    async with get_session() as session:
        # ON CONFLICT DO NOTHING — не перетираем referred_by для существующих
        stmt = (
            insert(User)
            .values(
                telegram_id=telegram_id,
                username=username,
                referred_by=referred_by,
            )
            .on_conflict_do_nothing(index_elements=["telegram_id"])
        )
        await session.execute(stmt)
