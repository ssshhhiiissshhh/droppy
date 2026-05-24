"""Тесты на fallback-хэндлер: ответы на медиа и голосовые."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from marketmon.bot.handlers.fallback import (
    MEDIA_REPLY,
    VOICE_REPLY,
    handle_media,
    handle_unknown,
    handle_voice,
)


def _msg() -> SimpleNamespace:
    """Минимальный fake-Message — нам нужен только метод reply."""
    return SimpleNamespace(reply=AsyncMock())


@pytest.mark.asyncio
async def test_voice_message_gets_voice_reply() -> None:
    msg = _msg()
    await handle_voice(msg)
    msg.reply.assert_awaited_once_with(VOICE_REPLY)


@pytest.mark.asyncio
async def test_media_message_gets_media_reply() -> None:
    msg = _msg()
    await handle_media(msg)
    msg.reply.assert_awaited_once_with(MEDIA_REPLY)


@pytest.mark.asyncio
async def test_unknown_message_gets_media_reply() -> None:
    msg = _msg()
    await handle_unknown(msg)
    msg.reply.assert_awaited_once_with(MEDIA_REPLY)


def test_voice_reply_mentions_voice_specifically() -> None:
    # Юзер просил, чтобы было видно, что голосовые не разбираются — а не общая отписка
    assert "голос" in VOICE_REPLY.lower()


def test_media_reply_mentions_format() -> None:
    assert "ссылку" in MEDIA_REPLY.lower() or "артикул" in MEDIA_REPLY.lower()
