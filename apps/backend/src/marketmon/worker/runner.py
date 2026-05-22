"""APScheduler setup — крутит периодические задачи."""

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from marketmon.config import settings
from marketmon.worker.jobs import poll_prices_job


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    scheduler.add_job(
        poll_prices_job,
        "interval",
        minutes=settings.wb_poll_interval_minutes,
        kwargs={"bot": bot},
        id="poll_prices",
        next_run_time=None,  # запускается по интервалу, не сразу
    )
    return scheduler
