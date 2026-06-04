"""Small in-process sliding-window rate limiter.

This protects the current single-process deployment from accidental bursts and
basic spam. If/when backend replicas appear, replace this implementation with a
shared Redis/Postgres-backed limiter behind the same interface.
"""

import asyncio
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from math import ceil


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def hit(self, key: str, *, limit: int, window_seconds: int) -> RateLimitDecision:
        if limit <= 0 or window_seconds <= 0:
            return RateLimitDecision(allowed=True, retry_after_seconds=0)

        now = time.monotonic()
        cutoff = now - window_seconds

        async with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= cutoff:
                hits.popleft()

            if len(hits) >= limit:
                retry_after = max(1, ceil(window_seconds - (now - hits[0])))
                return RateLimitDecision(allowed=False, retry_after_seconds=retry_after)

            hits.append(now)
            return RateLimitDecision(allowed=True, retry_after_seconds=0)

    async def clear(self) -> None:
        async with self._lock:
            self._hits.clear()


api_rate_limiter = InMemoryRateLimiter()
bot_rate_limiter = InMemoryRateLimiter()
