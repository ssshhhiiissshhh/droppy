import time

from marketmon.outbound import AsyncOutboundGate


async def test_outbound_gate_allows_first_call_and_delays_second() -> None:
    gate = AsyncOutboundGate()

    started = time.monotonic()
    await gate.wait(min_interval_seconds=0.05)
    first_elapsed = time.monotonic() - started

    await gate.wait(min_interval_seconds=0.05)
    second_elapsed = time.monotonic() - started

    assert first_elapsed < 0.02
    assert second_elapsed >= 0.035
