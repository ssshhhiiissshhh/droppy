"""Тесты на семантику PATCH /subscriptions/{article}.

Покрывают баг, где target_price не отличал "не передано" от "явный null",
и валидацию notify_on.
"""

from marketmon.api.routes.subscriptions import UpdateSubscriptionRequest


def test_target_price_unset_when_not_provided() -> None:
    req = UpdateSubscriptionRequest()
    assert "target_price" not in req.model_fields_set


def test_target_price_set_with_value() -> None:
    req = UpdateSubscriptionRequest(target_price=50000)
    assert "target_price" in req.model_fields_set
    assert req.target_price == 50000


def test_target_price_explicit_null_is_in_fields_set() -> None:
    """Явное null должно отличаться от unset — иначе цель нельзя очистить."""
    req = UpdateSubscriptionRequest(target_price=None)
    assert "target_price" in req.model_fields_set
    assert req.target_price is None


def test_target_price_from_json_null_is_in_fields_set() -> None:
    """Через model_validate (как FastAPI делает) — то же самое."""
    req = UpdateSubscriptionRequest.model_validate({"target_price": None})
    assert "target_price" in req.model_fields_set
    assert req.target_price is None


def test_only_notify_on_does_not_touch_target_price() -> None:
    req = UpdateSubscriptionRequest.model_validate({"notify_on": "drop_5pct"})
    assert "notify_on" in req.model_fields_set
    assert "target_price" not in req.model_fields_set


def test_target_price_negative_rejected() -> None:
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        UpdateSubscriptionRequest(target_price=-1)
