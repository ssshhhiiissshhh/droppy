"""Тесты на FastAPI-зависимость get_current_user_id."""

import pytest
from fastapi import HTTPException

from marketmon.api.deps import get_current_user_id


async def test_rejects_missing_header() -> None:
    with pytest.raises(HTTPException) as exc:
        await get_current_user_id(authorization=None)
    assert exc.value.status_code == 401


async def test_rejects_unknown_scheme() -> None:
    with pytest.raises(HTTPException):
        await get_current_user_id(authorization="Bearer abc")


async def test_accepts_dev_scheme_in_dev_env(monkeypatch) -> None:
    from marketmon.api import deps

    monkeypatch.setattr(deps.settings, "env", "dev")
    user_id = await get_current_user_id(authorization="dev 1223715764")
    assert user_id == 1223715764


async def test_rejects_dev_scheme_in_prod(monkeypatch) -> None:
    from marketmon.api import deps

    monkeypatch.setattr(deps.settings, "env", "prod")
    with pytest.raises(HTTPException):
        await get_current_user_id(authorization="dev 1223715764")


async def test_rejects_dev_scheme_with_garbage_id(monkeypatch) -> None:
    from marketmon.api import deps

    monkeypatch.setattr(deps.settings, "env", "dev")
    with pytest.raises(HTTPException):
        await get_current_user_id(authorization="dev not_a_number")


async def test_rejects_bad_tma_hash() -> None:
    # initData без HMAC должна вернуть 401
    with pytest.raises(HTTPException):
        await get_current_user_id(authorization="tma user=%7B%22id%22%3A1%7D&auth_date=1")
