"""/start — онбординг + обработка реферального параметра."""

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message
from sqlalchemy.dialects.postgresql import insert

from marketmon.db.models import User
from marketmon.db.session import get_session
from marketmon.services.referrals import parse_start_param

router = Router(name="start")


WELCOME_TEXT = (
    "👋 Привет! Я Droppy — слежу за ценами на Wildberries.\n\n"
    "Просто пришли мне ссылку на товар или артикул, "
    "и я буду уведомлять, когда цена упадёт.\n\n"
    "Открой мини-приложение, чтобы видеть дашборд, графики и менять настройки."
)


@router.message(CommandStart(deep_link=True))
async def cmd_start_with_param(message: Message, command: CommandObject) -> None:
    parsed = parse_start_param(command.args)
    referrer_id = parsed["referrer_id"]

    await _ensure_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        referred_by=referrer_id,
    )

    extra = ""
    if referrer_id:
        extra = "\n\n✨ Тебя пригласил друг — спасибо ему за это!"

    await message.answer(WELCOME_TEXT + extra)


@router.message(CommandStart())
async def cmd_start_plain(message: Message) -> None:
    await _ensure_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        referred_by=None,
    )
    await message.answer(WELCOME_TEXT)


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
