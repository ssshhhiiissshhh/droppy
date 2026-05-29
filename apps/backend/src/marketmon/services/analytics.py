"""Simple product analytics backed by Postgres."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.db.models import AnalyticsEvent

EVENT_BOT_START = "bot_start"
EVENT_MINIAPP_OPEN = "miniapp_open"
EVENT_PRODUCT_ADD = "product_add"
EVENT_TARGET_SET = "target_set"
EVENT_PRODUCT_DELETE = "product_delete"
EVENT_ACCOUNT_DELETE = "account_delete"


async def track_event(
    session: AsyncSession,
    *,
    event_name: str,
    source: str,
    user_id: int | None = None,
    product_id: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    """Persist a compact analytics event without raw user messages or tokens."""
    session.add(
        AnalyticsEvent(
            user_id=user_id,
            event_name=event_name,
            source=source,
            product_id=product_id,
            event_metadata=dict(metadata or {}),
        )
    )
    await session.flush()
