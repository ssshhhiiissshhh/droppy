"""Bot-facing abuse protection helpers."""

from aiogram.types import Message

from marketmon.config import settings
from marketmon.rate_limit import bot_rate_limiter


async def allow_bot_action(
    *,
    user_id: int,
    action: str,
    limit: int,
    window_seconds: int,
) -> bool:
    decision = await bot_rate_limiter.hit(
        f"bot:{action}:user:{user_id}",
        limit=limit,
        window_seconds=window_seconds,
    )
    return decision.allowed


async def maybe_reply_rate_limited(message: Message) -> None:
    from_user = message.from_user
    if from_user is None:
        return

    decision = await bot_rate_limiter.hit(
        f"bot:rate_notice:user:{from_user.id}",
        limit=1,
        window_seconds=settings.bot_rate_notice_window_seconds,
    )
    if decision.allowed:
        await message.reply("Слишком много запросов подряд. Подожди немного и попробуй еще раз.")
