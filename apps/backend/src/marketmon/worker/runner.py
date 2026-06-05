"""APScheduler setup — крутит периодические задачи."""

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from marketmon.config import settings
from marketmon.worker.jobs import hydrate_wb_products_job, poll_prices_job


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone="UTC")
    # Fixed daily cron avoids extra paid Ozon checks after backend restarts.
    scheduler.add_job(
        poll_prices_job,
        "cron",
        hour=settings.price_poll_hour_utc,
        minute=0,
        kwargs={"bot": bot},
        id="poll_prices",
    )
    scheduler.add_job(
        hydrate_wb_products_job,
        "interval",
        minutes=settings.wb_hydration_interval_minutes,
        id="hydrate_wb_products",
    )
    return scheduler
