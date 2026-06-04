"""Shared outbound throttling for marketplace/provider calls."""

import asyncio
import time


class AsyncOutboundGate:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._next_at = 0.0

    async def wait(self, *, min_interval_seconds: float) -> None:
        if min_interval_seconds <= 0:
            return

        async with self._lock:
            now = time.monotonic()
            sleep_for = max(0.0, self._next_at - now)
            if sleep_for:
                await asyncio.sleep(sleep_for)
                now = time.monotonic()
            self._next_at = now + min_interval_seconds

    async def reset(self) -> None:
        async with self._lock:
            self._next_at = 0.0


wb_outbound_gate = AsyncOutboundGate()
ozon_outbound_gate = AsyncOutboundGate()
