"""Регрессионный тест: get_db() должен коммитить транзакцию.

Был баг: yield без commit — все PATCH'и тихо откатывались.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from marketmon.api.deps import get_db


@pytest.mark.asyncio
async def test_get_db_commits_on_success() -> None:
    fake_session = AsyncMock()
    fake_session.commit = AsyncMock()
    fake_session.rollback = AsyncMock()

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=fake_session)
    cm.__aexit__ = AsyncMock(return_value=None)

    with patch("marketmon.api.deps.SessionLocal", return_value=cm):
        gen = get_db()
        session = await gen.__anext__()
        assert session is fake_session
        # Имитируем нормальное завершение зависимости FastAPI
        with pytest.raises(StopAsyncIteration):
            await gen.__anext__()

    fake_session.commit.assert_awaited_once()
    fake_session.rollback.assert_not_called()


@pytest.mark.asyncio
async def test_get_db_rolls_back_on_exception() -> None:
    fake_session = AsyncMock()
    fake_session.commit = AsyncMock()
    fake_session.rollback = AsyncMock()

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=fake_session)
    cm.__aexit__ = AsyncMock(return_value=None)

    with patch("marketmon.api.deps.SessionLocal", return_value=cm):
        gen = get_db()
        await gen.__anext__()
        with pytest.raises(RuntimeError):
            await gen.athrow(RuntimeError("boom"))

    fake_session.commit.assert_not_called()
    fake_session.rollback.assert_awaited_once()
