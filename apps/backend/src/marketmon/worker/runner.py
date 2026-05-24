"""APScheduler setup — крутит периодические задачи."""

from datetime import UTC, datetime, timedelta

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from marketmon.config import settings
from marketmon.worker.jobs import poll_prices_job


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    # Локальный хостинг + редкие запуски = ощущение, что цены не меняются.
    # Делаем первый прогон через 10 секунд после старта (даём API подняться),
    # дальше — по интервалу.
    scheduler.add_job(
        poll_prices_job,
        "interval",
        minutes=settings.wb_poll_interval_minutes,
        kwargs={"bot": bot},
        id="poll_prices",
        next_run_time=datetime.now(UTC) + timedelta(seconds=10),
    )
    return scheduler
