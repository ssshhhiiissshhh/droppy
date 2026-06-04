"""API rate-limit helpers."""

from fastapi import HTTPException, status

from marketmon.rate_limit import api_rate_limiter


async def enforce_user_rate_limit(
    *,
    user_id: int,
    action: str,
    limit: int,
    window_seconds: int,
) -> None:
    decision = await api_rate_limiter.hit(
        f"api:{action}:user:{user_id}",
        limit=limit,
        window_seconds=window_seconds,
    )
    if decision.allowed:
        return

    raise HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="Too many requests. Try again later.",
        headers={"Retry-After": str(decision.retry_after_seconds)},
    )
