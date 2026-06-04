"""Main entrypoint: запускает бота, API и шедулер в одном asyncio loop."""

import asyncio
from typing import Any

import sentry_sdk
import structlog
import uvicorn
from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramUnauthorizedError
from aiogram.types import (
    BotCommand,
    MenuButtonCommands,
    MenuButtonWebApp,
    TelegramObject,
    Update,
    WebAppInfo,
)

from marketmon.api.main import create_app
from marketmon.bot.main import create_bot, create_dispatcher
from marketmon.config import settings
from marketmon.logging import setup_logging
from marketmon.worker.runner import create_scheduler

log = structlog.get_logger("app")
SENSITIVE_EVENT_KEYS = {"authorization", "cookie", "set-cookie", "bot_token", "initdata", "token"}


def scrub_sentry_event(event: dict[str, Any], _hint: dict[str, Any]) -> dict[str, Any]:
    request = event.get("request")
    if isinstance(request, dict):
        headers = request.get("headers")
        if isinstance(headers, dict):
            for key in list(headers):
                if key.lower() in SENSITIVE_EVENT_KEYS:
                    headers[key] = "[Filtered]"

    extra = event.get("extra")
    if isinstance(extra, dict):
        for key in list(extra):
            if key.lower() in SENSITIVE_EVENT_KEYS:
                extra[key] = "[Filtered]"

    return event


class LogUpdatesMiddleware(BaseMiddleware):
    """Логирует каждый входящий апдейт от Telegram, чтобы видеть что бот их получает."""

    async def __call__(self, handler, event: TelegramObject, data: dict):
        if isinstance(event, Update):
            kind = "message" if event.message else event.event_type
            text = event.message.text if event.message and event.message.text else None
            log.info(
                "tg_update",
                kind=kind,
                has_text=text is not None,
                text_length=len(text) if text else 0,
            )
        return await handler(event, data)


async def main() -> None:
    setup_logging()

    if settings.sentry_dsn:
        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.env,
            before_send=scrub_sentry_event,
        )
        log.info("sentry_initialized")

    bot = create_bot()

    # Pre-flight: валидируем токен и сбрасываем возможный webhook,
    # иначе getUpdates будет молчать пока webhook включён.
    try:
        me = await bot.get_me()
    except TelegramUnauthorizedError:
        log.error("bot_token_invalid")
        raise SystemExit(
            "BOT_TOKEN недействителен. Проверь .env — токен должен быть свежим из @BotFather "
            "без кавычек."
        ) from None

    log.info("bot_authenticated", username=me.username, first_name=me.first_name, id=me.id)

    webhook = await bot.get_webhook_info()
    if webhook.url:
        log.warning("webhook_found_clearing", url=webhook.url)
        await bot.delete_webhook(drop_pending_updates=True)
    else:
        # Всё равно сбрасываем pending — на случай если кто-то их забрал недавно
        await bot.delete_webhook(drop_pending_updates=True)
    log.info("polling_ready")

    # Меню команд в TG слева от поля ввода
    await bot.set_my_commands(
        [
            BotCommand(command="list", description="Мои подписки"),
            BotCommand(command="ozon", description="Проверки цен Ozon"),
            BotCommand(command="delete", description="Удалить товар"),
            BotCommand(command="privacy", description="Данные и правила"),
            BotCommand(command="terms", description="Условия использования"),
            BotCommand(command="support", description="Поддержка"),
            BotCommand(command="paysupport", description="Поддержка платежей"),
            BotCommand(command="delete_me", description="Удалить мои данные"),
            BotCommand(command="help", description="Что я умею"),
            BotCommand(command="start", description="Начать заново"),
        ]
    )

    # Menu Button: если задан URL мини-аппа — кнопка открывает его, иначе — список команд
    if settings.miniapp_url:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="Droppy",
                web_app=WebAppInfo(url=settings.miniapp_url),
            )
        )
        log.info("menu_button_set_to_webapp", url=settings.miniapp_url)
    else:
        await bot.set_chat_menu_button(menu_button=MenuButtonCommands())

    dispatcher = create_dispatcher()
    dispatcher.update.outer_middleware(LogUpdatesMiddleware())

    scheduler = create_scheduler(bot) if settings.run_scheduler_in_backend else None
    api = create_app()

    api_config = uvicorn.Config(
        api,
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
        access_log=False,
    )
    api_server = uvicorn.Server(api_config)

    log.info(
        "starting",
        env=settings.env,
        api_port=settings.api_port,
        daily_poll_hour_utc=settings.price_poll_hour_utc,
        bot_username=me.username,
        scheduler_enabled=settings.run_scheduler_in_backend,
    )

    if scheduler is not None:
        scheduler.start()
    try:
        await asyncio.gather(
            dispatcher.start_polling(bot, handle_signals=False),
            api_server.serve(),
        )
    finally:
        if scheduler is not None:
            scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
