import pytest
from fastapi import HTTPException

from marketmon.api.rate_limit import enforce_user_rate_limit
from marketmon.rate_limit import InMemoryRateLimiter, api_rate_limiter


async def test_in_memory_rate_limiter_blocks_after_limit() -> None:
    limiter = InMemoryRateLimiter()

    first = await limiter.hit("key", limit=2, window_seconds=60)
    second = await limiter.hit("key", limit=2, window_seconds=60)
    third = await limiter.hit("key", limit=2, window_seconds=60)

    assert first.allowed is True
    assert second.allowed is True
    assert third.allowed is False
    assert third.retry_after_seconds > 0


async def test_api_rate_limit_raises_429_with_retry_after() -> None:
    await api_rate_limiter.clear()

    await enforce_user_rate_limit(
        user_id=1001,
        action="test_action",
        limit=1,
        window_seconds=60,
    )

    with pytest.raises(HTTPException) as exc_info:
        await enforce_user_rate_limit(
            user_id=1001,
            action="test_action",
            limit=1,
            window_seconds=60,
        )

    assert exc_info.value.status_code == 429
    assert int(exc_info.value.headers["Retry-After"]) > 0
