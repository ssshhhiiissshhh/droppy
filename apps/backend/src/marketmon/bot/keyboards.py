"""Готовые reply-кнопки для бота."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from marketmon.config import settings


def miniapp_button(text: str = "Открыть Droppy") -> InlineKeyboardMarkup | None:
    """Inline-кнопка «Открыть мини-апп». Возвращает None если URL мини-аппа не задан."""
    if not settings.miniapp_url:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, web_app=WebAppInfo(url=settings.miniapp_url))]
        ]
    )
