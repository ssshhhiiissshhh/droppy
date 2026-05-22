"""Тесты логики триггеров уведомлений."""

from marketmon.db.models import Subscription
from marketmon.services.notifications import (
    evaluate_price_change,
    evaluate_stock_return,
)


def _make_sub(notify_on: str = "any_drop", target: int | None = None) -> Subscription:
    return Subscription(
        user_id=1,
        product_id=1,
        added_price=10000,
        target_price=target,
        notify_on=notify_on,
        paused=False,
    )


def test_any_drop_triggers_on_decrease() -> None:
    decision = evaluate_price_change(_make_sub("any_drop"), new_price=900, old_price=1000)
    assert decision.should_send
    assert decision.alert_type == "price_drop"


def test_any_drop_silent_on_increase() -> None:
    decision = evaluate_price_change(_make_sub("any_drop"), new_price=1100, old_price=1000)
    assert not decision.should_send


def test_drop_5pct_below_threshold_silent() -> None:
    decision = evaluate_price_change(_make_sub("drop_5pct"), new_price=970, old_price=1000)
    # 3% падение — должно молчать
    assert not decision.should_send


def test_drop_5pct_above_threshold_fires() -> None:
    decision = evaluate_price_change(_make_sub("drop_5pct"), new_price=940, old_price=1000)
    # 6% падение — должно сработать
    assert decision.should_send


def test_below_target_fires_when_price_at_or_under() -> None:
    sub = _make_sub("below_target", target=800)
    assert evaluate_price_change(sub, new_price=800, old_price=1000).should_send
    assert evaluate_price_change(sub, new_price=750, old_price=1000).should_send


def test_below_target_silent_when_above_target() -> None:
    sub = _make_sub("below_target", target=800)
    assert not evaluate_price_change(sub, new_price=850, old_price=1000).should_send


def test_back_in_stock_fires_on_transition() -> None:
    sub = _make_sub("back_in_stock")
    assert evaluate_stock_return(sub, new_in_stock=True, old_in_stock=False).should_send


def test_back_in_stock_silent_for_wrong_rule() -> None:
    sub = _make_sub("any_drop")
    assert not evaluate_stock_return(sub, new_in_stock=True, old_in_stock=False).should_send
