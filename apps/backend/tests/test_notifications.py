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
    assert decision.reason == "first_drop"


def test_any_drop_silent_on_increase() -> None:
    decision = evaluate_price_change(_make_sub("any_drop"), new_price=1100, old_price=1000)
    assert not decision.should_send


def test_any_drop_silent_when_drop_is_still_above_added_price() -> None:
    sub = _make_sub("any_drop")
    sub.added_price = 570600

    decision = evaluate_price_change(sub, new_price=608900, old_price=610900)

    assert not decision.should_send


def test_any_drop_sends_new_low_after_previous_alert() -> None:
    sub = _make_sub("any_drop")
    sub.added_price = 500000
    sub.last_price_alert_price = 300000
    sub.max_price_since_alert = 300000

    decision = evaluate_price_change(sub, new_price=280000, old_price=310000)

    assert decision.should_send
    assert decision.reason == "new_low"
    assert decision.reference_price == 300000


def test_any_drop_sends_repeat_drop_after_meaningful_recovery() -> None:
    sub = _make_sub("any_drop")
    sub.added_price = 500000
    sub.last_price_alert_price = 300000
    sub.max_price_since_alert = 400000

    decision = evaluate_price_change(sub, new_price=350000, old_price=400000)

    assert decision.should_send
    assert decision.reason == "repeat_drop"
    assert decision.reference_price == 400000


def test_any_drop_silent_when_repeat_drop_is_not_meaningful() -> None:
    sub = _make_sub("any_drop")
    sub.added_price = 500000
    sub.last_price_alert_price = 300000
    sub.max_price_since_alert = 320000

    decision = evaluate_price_change(sub, new_price=310000, old_price=320000)

    assert not decision.should_send
    assert decision.next_max_price_since_alert == 320000


def test_drop_5pct_below_threshold_silent() -> None:
    decision = evaluate_price_change(_make_sub("drop_5pct"), new_price=9700, old_price=10000)
    # 3% падение — должно молчать
    assert not decision.should_send


def test_drop_5pct_above_threshold_fires() -> None:
    decision = evaluate_price_change(_make_sub("drop_5pct"), new_price=9400, old_price=10000)
    # 6% падение — должно сработать
    assert decision.should_send


def test_drop_5pct_uses_added_price_not_previous_peak() -> None:
    sub = _make_sub("drop_5pct")
    sub.added_price = 570600

    decision = evaluate_price_change(sub, new_price=608900, old_price=610900)

    assert not decision.should_send


def test_drop_10pct_uses_added_price() -> None:
    sub = _make_sub("drop_10pct")
    sub.added_price = 10000

    assert evaluate_price_change(sub, new_price=9100, old_price=12000).should_send is False
    assert evaluate_price_change(sub, new_price=9000, old_price=12000).should_send is True


def test_drop_10pct_silent_until_next_discount_step() -> None:
    sub = _make_sub("drop_10pct")
    sub.added_price = 10000
    sub.last_price_alert_price = 9000
    sub.max_price_since_alert = 9000

    assert not evaluate_price_change(sub, new_price=8100, old_price=8500).should_send

    decision = evaluate_price_change(sub, new_price=7900, old_price=8100)

    assert decision.should_send
    assert decision.reason == "new_low"
    assert decision.reference_price == 9000


def test_drop_10pct_sends_repeat_after_recovery_even_without_new_step() -> None:
    sub = _make_sub("drop_10pct")
    sub.added_price = 10000
    sub.last_price_alert_price = 8000
    sub.max_price_since_alert = 8800

    decision = evaluate_price_change(sub, new_price=8300, old_price=8800)

    assert decision.should_send
    assert decision.reason == "repeat_drop"
    assert decision.reference_price == 8800


def test_below_target_fires_when_price_at_or_under() -> None:
    sub = _make_sub("below_target", target=800)
    decision = evaluate_price_change(sub, new_price=800, old_price=1000)
    assert decision.should_send
    assert decision.reason == "target_reached"
    assert decision.reference_price == 800


def test_below_target_silent_when_above_target() -> None:
    sub = _make_sub("below_target", target=800)
    assert not evaluate_price_change(sub, new_price=850, old_price=1000).should_send


def test_below_target_rearms_only_after_leaving_target_zone() -> None:
    sub = _make_sub("below_target", target=80000)
    sub.target_alert_armed = False

    inside = evaluate_price_change(sub, new_price=79000, old_price=81000)
    assert not inside.should_send
    assert inside.next_target_alert_armed is False

    recovered = evaluate_price_change(sub, new_price=103000, old_price=79000)
    assert not recovered.should_send
    assert recovered.next_target_alert_armed is True

    sub.target_alert_armed = recovered.next_target_alert_armed
    reached_again = evaluate_price_change(sub, new_price=80000, old_price=103000)
    assert reached_again.should_send
    assert reached_again.reason == "target_reached"


def test_back_in_stock_fires_on_transition() -> None:
    sub = _make_sub("back_in_stock")
    assert evaluate_stock_return(sub, new_in_stock=True, old_in_stock=False).should_send


def test_back_in_stock_ignores_price_rule() -> None:
    sub = _make_sub("any_drop")
    assert evaluate_stock_return(sub, new_in_stock=True, old_in_stock=False).should_send


def test_back_in_stock_silent_without_transition() -> None:
    sub = _make_sub("any_drop")
    assert not evaluate_stock_return(sub, new_in_stock=True, old_in_stock=True).should_send
