"""Main entrypoint: запускает бота, API и шедулер в одном asyncio loop."""

import asyncio

import sentry_sdk
import structlog
import uvicorn

from marketmon.api.main import create_app
from marketmon.bot.main import create_bot, create_dispatcher
from marketmon.config import settings
from marketmon.logging import setup_logging
from marketmon.worker.runner import create_scheduler


async def main() -> None:
    setup_logging()
    logger = structlog.get_logger("app")

    if settings.sentry_dsn:
        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.env)
        logger.info("sentry_initialized")

    bot = create_bot()
    dispatcher = create_dispatcher()
    scheduler = create_scheduler(bot)
    api = create_app()

    api_config = uvicorn.Config(
        api,
        host=settings.api_host,
        port=settings.api_port,
        log_level=settings.log_level.lower(),
        access_log=False,
    )
    api_server = uvicorn.Server(api_config)

    logger.info(
        "starting",
        env=settings.env,
        api_port=settings.api_port,
        poll_interval=settings.wb_poll_interval_minutes,
    )

    scheduler.start()
    try:
        await asyncio.gather(
            dispatcher.start_polling(bot, handle_signals=False),
            api_server.serve(),
        )
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
