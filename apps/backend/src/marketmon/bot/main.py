"""Сборка aiogram-бота, регистрация хэндлеров."""

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from marketmon.bot.handlers import add_product, fallback, list_products, start
from marketmon.bot.handlers import help as help_handler
from marketmon.config import settings


def create_bot() -> Bot:
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    # Команды — раньше add_product, который ловит любой текст
    dp.include_router(start.router)
    dp.include_router(help_handler.router)
    dp.include_router(list_products.router)
    dp.include_router(add_product.router)
    # Fallback регистрируем последним: ловит то, что не подобрали другие роутеры
    # (голосовые, медиа, стикеры и т.п.)
    dp.include_router(fallback.router)
    return dp
