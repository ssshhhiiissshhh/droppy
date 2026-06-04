"""Worker-only entrypoint for scheduled price polling."""

import asyncio

import sentry_sdk
import structlog

from marketmon.app import scrub_sentry_event
from marketmon.bot.main import create_bot
from marketmon.config import settings
from marketmon.logging import setup_logging
from marketmon.worker.runner import create_scheduler

log = structlog.get_logger("worker")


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
    scheduler = create_scheduler(bot)

    scheduler.start()
    log.info(
        "worker_started",
        daily_poll_hour_utc=settings.price_poll_hour_utc,
        ozon_poll_enabled=settings.ozon_poll_enabled,
    )

    try:
        while True:
            await asyncio.sleep(settings.worker_heartbeat_seconds)
            log.info("worker_heartbeat")
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
