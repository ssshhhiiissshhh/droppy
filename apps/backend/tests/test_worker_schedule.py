from apscheduler.triggers.cron import CronTrigger

from marketmon.worker.runner import create_scheduler


def test_price_worker_uses_daily_cron(monkeypatch) -> None:
    monkeypatch.setattr("marketmon.worker.runner.settings.price_poll_hour_utc", 7)

    scheduler = create_scheduler(bot=object())
    job = scheduler.get_job("poll_prices")

    assert job is not None
    assert isinstance(job.trigger, CronTrigger)
    assert str(job.trigger) == "cron[hour='7', minute='0']"
