"""Готовые inline-кнопки для бота."""

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

from marketmon.config import settings

DELETE_CALLBACK_PREFIX = "del:"
SHOW_LIST_CALLBACK = "list"
OZON_SHOP_CALLBACK = "ozon_shop"


def miniapp_button(text: str = "Открыть Droppy") -> InlineKeyboardMarkup | None:
    """Inline-кнопка «Открыть мини-апп». Возвращает None если URL мини-аппа не задан."""
    if not settings.miniapp_url:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, web_app=WebAppInfo(url=settings.miniapp_url))]
        ]
    )


def _miniapp_url(path: str = "") -> str:
    if not path:
        return settings.miniapp_url or ""
    return f"{(settings.miniapp_url or '').rstrip('/')}/{path.lstrip('/')}"


def product_card_keyboard(
    product_id: int,
    text: str = "Открыть карточку в Droppy",
) -> InlineKeyboardMarkup | None:
    """Inline-кнопка для перехода к карточке товара в Mini App."""
    if not settings.miniapp_url:
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=text,
                    web_app=WebAppInfo(url=_miniapp_url(f"/products/{product_id}")),
                )
            ]
        ]
    )


def main_menu_keyboard() -> InlineKeyboardMarkup:
    """Основные действия бота: открыть Mini App и показать список товаров."""
    rows: list[list[InlineKeyboardButton]] = []
    if settings.miniapp_url:
        rows.append(
            [
                InlineKeyboardButton(
                    text="Открыть Droppy", web_app=WebAppInfo(url=settings.miniapp_url)
                )
            ]
        )
    rows.append([InlineKeyboardButton(text="Мои товары", callback_data=SHOW_LIST_CALLBACK)])
    rows.append([InlineKeyboardButton(text="Проверки Ozon", callback_data=OZON_SHOP_CALLBACK)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def product_added_keyboard(product_id: int) -> InlineKeyboardMarkup:
    """Действия после успешного добавления товара."""
    rows: list[list[InlineKeyboardButton]] = []
    card_keyboard = product_card_keyboard(product_id)
    if card_keyboard is not None:
        rows.extend(card_keyboard.inline_keyboard)
    rows.append(
        [
            InlineKeyboardButton(text="Мои товары", callback_data=SHOW_LIST_CALLBACK),
            InlineKeyboardButton(
                text="Удалить",
                callback_data=f"{DELETE_CALLBACK_PREFIX}{product_id}",
            ),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
