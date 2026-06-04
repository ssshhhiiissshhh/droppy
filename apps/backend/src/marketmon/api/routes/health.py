"""Health and readiness endpoints."""

from fastapi import APIRouter
from sqlalchemy import text

from marketmon.db.session import SessionLocal

router = APIRouter(tags=["health"])


@router.get("/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health")
@router.get("/ready")
async def ready() -> dict[str, str]:
    async with SessionLocal() as session:
        await session.execute(text("select 1"))
    return {"status": "ok", "database": "ok"}
