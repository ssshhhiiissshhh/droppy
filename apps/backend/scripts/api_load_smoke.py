"""Small authenticated API load smoke for staging/production checks.

This is intentionally modest: it verifies that authenticated reads survive a
short burst and stay within a latency budget. It is not a substitute for a full
capacity test.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import statistics
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx


@dataclass(frozen=True)
class LoadSmokeConfig:
    base_url: str
    bot_token: str
    user_id: int
    requests: int
    concurrency: int
    p95_budget_ms: int


def load_config() -> LoadSmokeConfig:
    bot_token = os.environ.get("DROPPY_LOAD_BOT_TOKEN") or os.environ.get("BOT_TOKEN")
    if not bot_token:
        raise SystemExit("DROPPY_LOAD_BOT_TOKEN or BOT_TOKEN is required")

    return LoadSmokeConfig(
        base_url=os.environ.get("DROPPY_LOAD_BASE_URL", "http://127.0.0.1:8000").rstrip("/"),
        bot_token=bot_token,
        user_id=int(os.environ.get("DROPPY_LOAD_USER_ID", "999001")),
        requests=int(os.environ.get("DROPPY_LOAD_REQUESTS", "50")),
        concurrency=int(os.environ.get("DROPPY_LOAD_CONCURRENCY", "10")),
        p95_budget_ms=int(os.environ.get("DROPPY_LOAD_P95_BUDGET_MS", "750")),
    )


def build_init_data(*, bot_token: str, user_id: int) -> str:
    payload = {
        "auth_date": str(int(time.time())),
        "user": json.dumps({"id": user_id, "first_name": "LoadSmoke"}, separators=(",", ":")),
    }
    data_check_string = "\n".join(f"{key}={value}" for key, value in sorted(payload.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    payload["hash"] = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    return urlencode(payload)


async def run_one(client: httpx.AsyncClient, index: int) -> float:
    started = time.perf_counter()
    response = await client.get("/api/v1/me")
    response.raise_for_status()
    payload = response.json()
    if "telegram_id" not in payload:
        raise RuntimeError(f"missing telegram_id in response {index}")
    return (time.perf_counter() - started) * 1000


async def run(config: LoadSmokeConfig) -> None:
    init_data = build_init_data(bot_token=config.bot_token, user_id=config.user_id)
    semaphore = asyncio.Semaphore(config.concurrency)
    latencies: list[float] = []
    errors = 0

    async with httpx.AsyncClient(
        base_url=config.base_url,
        timeout=10,
        headers={"Authorization": f"tma {init_data}"},
    ) as client:

        async def bounded(index: int) -> None:
            nonlocal errors
            async with semaphore:
                try:
                    latencies.append(await run_one(client, index))
                except Exception as exc:
                    errors += 1
                    print(f"request_failed index={index} error={exc}")

        await asyncio.gather(*(bounded(index) for index in range(config.requests)))

    if not latencies:
        raise SystemExit("load_smoke_failed reason=no_successful_requests")

    sorted_latencies = sorted(latencies)
    p95 = sorted_latencies[int(len(sorted_latencies) * 0.95) - 1]
    avg = statistics.fmean(latencies)
    print(
        "load_smoke_result "
        f"requests={config.requests} successful={len(latencies)} errors={errors} "
        f"avg_ms={avg:.1f} p95_ms={p95:.1f} budget_ms={config.p95_budget_ms}"
    )

    if errors:
        raise SystemExit("load_smoke_failed reason=request_errors")
    if p95 > config.p95_budget_ms:
        raise SystemExit("load_smoke_failed reason=p95_budget")


if __name__ == "__main__":
    asyncio.run(run(load_config()))
