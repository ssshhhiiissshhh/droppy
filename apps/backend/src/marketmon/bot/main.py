"""Сборка aiogram-бота, регистрация хэндлеров."""

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode

from marketmon.bot.handlers import account, add_product, fallback, list_products, payments, start
from marketmon.bot.handlers import help as help_handler
from marketmon.config import settings


def create_bot() -> Bot:
    # Прокси нужен при разработке из РФ без VPN — RKN блокирует api.telegram.org.
    # На VPS вне РФ оставить BOT_PROXY пустым.
    session = AiohttpSession(proxy=settings.bot_proxy) if settings.bot_proxy else None
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session,
    )


def create_dispatcher() -> Dispatcher:
    dp = Dispatcher()
    # Команды — раньше add_product, который ловит любой текст
    dp.include_router(start.router)
    dp.include_router(help_handler.router)
    dp.include_router(account.router)
    dp.include_router(payments.router)
    dp.include_router(list_products.router)
    dp.include_router(add_product.router)
    # Fallback регистрируем последним: ловит то, что не подобрали другие роутеры
    # (голосовые, медиа, стикеры и т.п.)
    dp.include_router(fallback.router)
    return dp
