"""Fallback-хэндлер для не-текстовых сообщений.

Если пользователь шлёт фото/видео/документ/стикер — отвечаем подсказкой про формат.
Голосовые и видео-кружки явно не поддерживаем (их разбор не планируется).
"""

from aiogram import F, Router
from aiogram.types import Message

router = Router(name="fallback")


VOICE_REPLY = (
    "🎙 Голосовые я не понимаю — пришли, пожалуйста, текстом: ссылку на товар или артикул (число)."
)

MEDIA_REPLY = (
    "📎 Это не похоже на товар маркетплейса. "
    "Пришли ссылку на товар обычным текстом. Для Wildberries также подойдёт артикул."
)


@router.message(F.voice | F.video_note)
async def handle_voice(message: Message) -> None:
    await message.reply(VOICE_REPLY)


@router.message(
    F.photo
    | F.video
    | F.audio
    | F.document
    | F.sticker
    | F.animation
    | F.location
    | F.contact
    | F.poll
    | F.dice
)
async def handle_media(message: Message) -> None:
    await message.reply(MEDIA_REPLY)


# Совсем last-resort: что-то иное (например, edited_message без текста).
# Без фильтра — ловит всё, поэтому регистрируем последним.
@router.message()
async def handle_unknown(message: Message) -> None:
    await message.reply(MEDIA_REPLY)
