from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from marketmon.worker.runner import create_scheduler


def test_price_worker_uses_daily_cron(monkeypatch) -> None:
    monkeypatch.setattr("marketmon.worker.runner.settings.price_poll_hour_utc", 7)
    monkeypatch.setattr("marketmon.worker.runner.settings.wb_hydration_interval_minutes", 45)

    scheduler = create_scheduler(bot=object())
    job = scheduler.get_job("poll_prices")

    assert job is not None
    assert isinstance(job.trigger, CronTrigger)
    assert str(job.trigger) == "cron[hour='7', minute='0']"

    hydration_job = scheduler.get_job("hydrate_wb_products")
    assert hydration_job is not None
    assert isinstance(hydration_job.trigger, IntervalTrigger)
    assert hydration_job.trigger.interval.total_seconds() == 45 * 60
