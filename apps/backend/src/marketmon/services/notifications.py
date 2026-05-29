"""Принятие решений об уведомлениях. Логика триггеров без отправки."""

from dataclasses import dataclass

from marketmon.db.models import Subscription


@dataclass(frozen=True, slots=True)
class AlertDecision:
    """Результат проверки правила — нужно ли слать алёрт и почему."""

    should_send: bool
    alert_type: str  # 'price_drop' | 'back_in_stock' | ''


def evaluate_price_change(
    subscription: Subscription,
    new_price: int | None,
    old_price: int | None,
) -> AlertDecision:
    """Решить, посылать ли алёрт о падении цены.

    Для процентных правил считаем падение от цены добавления, а не от
    последнего случайного пика. Иначе сценарий 5 706 -> 6 109 -> 6 089
    выглядит для пользователя как рост цены, хотя внутри последнего poll'а
    это маленькое снижение.
    """
    if new_price is None or old_price is None:
        return AlertDecision(False, "")
    if new_price >= old_price:
        return AlertDecision(False, "")

    rule = subscription.notify_on

    if rule == "below_target":
        if subscription.target_price is None or new_price > subscription.target_price:
            return AlertDecision(False, "")
        return AlertDecision(True, "price_drop")

    if subscription.added_price <= 0:
        return AlertDecision(False, "")

    if rule == "any_drop":
        return AlertDecision(new_price < subscription.added_price, "price_drop")

    if rule == "drop_5pct":
        return AlertDecision(
            (subscription.added_price - new_price) / subscription.added_price >= 0.05,
            "price_drop",
        )

    if rule == "drop_10pct":
        return AlertDecision(
            (subscription.added_price - new_price) / subscription.added_price >= 0.10,
            "price_drop",
        )

    return AlertDecision(False, "")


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
