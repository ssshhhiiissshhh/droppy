"""Принятие решений об уведомлениях. Логика триггеров без отправки."""

from dataclasses import dataclass

from marketmon.db.models import Subscription

REARM_RISE_PCT = 5
REARM_RISE_KOP = 30_000
REPEAT_DROP_PCT = 5
REPEAT_DROP_KOP = 30_000
NEW_LOW_DROP_PCT = 3
NEW_LOW_DROP_KOP = 10_000
TARGET_REARM_PCT = 3
TARGET_REARM_KOP = 20_000


@dataclass(frozen=True, slots=True)
class AlertDecision:
    """Результат проверки правила — нужно ли слать алёрт и почему."""

    should_send: bool
    alert_type: str  # 'price_drop' | 'back_in_stock' | ''
    reason: str = ""  # 'first_drop' | 'new_low' | 'repeat_drop' | 'target_reached'
    reference_price: int | None = None
    next_max_price_since_alert: int | None = None
    next_target_alert_armed: bool | None = None


def _no_price_alert(
    *,
    subscription: Subscription,
    next_max_price_since_alert: int | None = None,
    next_target_alert_armed: bool | None = None,
) -> AlertDecision:
    return AlertDecision(
        False,
        "",
        next_max_price_since_alert=(
            subscription.max_price_since_alert
            if next_max_price_since_alert is None
            else next_max_price_since_alert
        ),
        next_target_alert_armed=(
            subscription.target_alert_armed
            if next_target_alert_armed is None
            else next_target_alert_armed
        ),
    )


def _price_alert(reason: str, reference_price: int | None = None) -> AlertDecision:
    return AlertDecision(
        True,
        "price_drop",
        reason=reason,
        reference_price=reference_price,
    )


def _is_meaningful_move(
    from_price: int,
    to_price: int,
    *,
    pct: int,
    kop: int,
) -> bool:
    diff = abs(to_price - from_price)
    return diff * 100 >= from_price * pct or diff >= kop


def _discount_pct(added_price: int, current_price: int) -> int:
    if added_price <= 0 or current_price >= added_price:
        return 0
    return (added_price - current_price) * 100 // added_price


def _next_max_since_alert(subscription: Subscription, new_price: int) -> int | None:
    last_alert_price = subscription.last_price_alert_price
    if last_alert_price is None:
        return subscription.max_price_since_alert
    current_max = subscription.max_price_since_alert or last_alert_price
    return max(current_max, new_price)


def _is_rearmed(subscription: Subscription, max_since_alert: int | None) -> bool:
    last_alert_price = subscription.last_price_alert_price
    if last_alert_price is None or max_since_alert is None or max_since_alert <= last_alert_price:
        return False
    return _is_meaningful_move(
        last_alert_price,
        max_since_alert,
        pct=REARM_RISE_PCT,
        kop=REARM_RISE_KOP,
    )


def _is_repeat_drop(max_since_alert: int | None, new_price: int) -> bool:
    if max_since_alert is None or new_price >= max_since_alert:
        return False
    return _is_meaningful_move(
        max_since_alert,
        new_price,
        pct=REPEAT_DROP_PCT,
        kop=REPEAT_DROP_KOP,
    )


def _is_new_low(last_alert_price: int | None, new_price: int) -> bool:
    if last_alert_price is None or new_price >= last_alert_price:
        return False
    return _is_meaningful_move(
        last_alert_price,
        new_price,
        pct=NEW_LOW_DROP_PCT,
        kop=NEW_LOW_DROP_KOP,
    )


def evaluate_price_change(
    subscription: Subscription,
    new_price: int | None,
    old_price: int | None,
) -> AlertDecision:
    """Решить, посылать ли алёрт о падении цены.

    Правила считают скидку от цены добавления, а локальные колебания цены
    используются только для re-arm и понятного текста повторных уведомлений.
    """
    if new_price is None or old_price is None:
        return _no_price_alert(subscription=subscription)

    next_max = _next_max_since_alert(subscription, new_price)

    rule = subscription.notify_on

    if rule == "below_target":
        return _evaluate_target_price_change(
            subscription=subscription,
            new_price=new_price,
            old_price=old_price,
            next_max=next_max,
        )

    if new_price >= old_price:
        return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)

    if subscription.added_price <= 0:
        return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)

    if rule == "any_drop":
        return _evaluate_any_drop(subscription, new_price, next_max)

    if rule == "drop_5pct":
        return _evaluate_percent_drop(subscription, new_price, next_max, step_pct=5)

    if rule == "drop_10pct":
        return _evaluate_percent_drop(subscription, new_price, next_max, step_pct=10)

    return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)


def _evaluate_any_drop(
    subscription: Subscription,
    new_price: int,
    next_max: int | None,
) -> AlertDecision:
    last_alert_price = subscription.last_price_alert_price
    if last_alert_price is None:
        if new_price < subscription.added_price:
            return _price_alert("first_drop")
        return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)

    if _is_new_low(last_alert_price, new_price):
        return _price_alert("new_low", reference_price=last_alert_price)

    if (
        new_price < subscription.added_price
        and _is_rearmed(subscription, next_max)
        and _is_repeat_drop(next_max, new_price)
    ):
        return _price_alert("repeat_drop", reference_price=next_max)

    return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)


def _evaluate_percent_drop(
    subscription: Subscription,
    new_price: int,
    next_max: int | None,
    *,
    step_pct: int,
) -> AlertDecision:
    current_discount = _discount_pct(subscription.added_price, new_price)
    if current_discount < step_pct:
        return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)

    last_alert_price = subscription.last_price_alert_price
    if last_alert_price is None:
        return _price_alert("first_drop")

    last_discount = _discount_pct(subscription.added_price, last_alert_price)
    if current_discount // step_pct > last_discount // step_pct:
        return _price_alert("new_low", reference_price=last_alert_price)

    if _is_rearmed(subscription, next_max) and _is_repeat_drop(next_max, new_price):
        return _price_alert("repeat_drop", reference_price=next_max)

    return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)


def _evaluate_target_price_change(
    *,
    subscription: Subscription,
    new_price: int,
    old_price: int,
    next_max: int | None,
) -> AlertDecision:
    target_price = subscription.target_price
    if target_price is None:
        return _no_price_alert(subscription=subscription, next_max_price_since_alert=next_max)

    target_armed = subscription.target_alert_armed is not False
    if new_price > target_price and _is_meaningful_move(
        target_price,
        new_price,
        pct=TARGET_REARM_PCT,
        kop=TARGET_REARM_KOP,
    ):
        target_armed = True

    if target_armed and old_price > target_price and new_price <= target_price:
        return _price_alert("target_reached", reference_price=target_price)

    return _no_price_alert(
        subscription=subscription,
        next_max_price_since_alert=next_max,
        next_target_alert_armed=target_armed,
    )


def evaluate_stock_return(
    subscription: Subscription,
    new_in_stock: bool,
    old_in_stock: bool | None,
) -> AlertDecision:
    """Решить, посылать ли алёрт о возвращении в наличие."""
    if subscription.notify_on != "back_in_stock":
        return AlertDecision(False, "")
    if old_in_stock is False and new_in_stock is True:
        return AlertDecision(True, "back_in_stock")
    return AlertDecision(False, "")
