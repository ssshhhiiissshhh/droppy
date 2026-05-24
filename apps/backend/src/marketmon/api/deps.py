"""Зависимости FastAPI: проверка Telegram initData, получение сессии БД."""

import hashlib
import hmac
import json
import time
from collections.abc import AsyncIterator
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from marketmon.config import settings
from marketmon.db.session import SessionLocal

INIT_DATA_MAX_AGE_SECONDS = 24 * 60 * 60  # 24 часа


def verify_init_data(init_data: str, bot_token: str) -> dict:
    """Проверить HMAC-подпись Telegram initData и вернуть распарсенные данные.

    Согласно https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
    """
    if not init_data:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing init data")

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    received_hash = parsed.pop("hash", None)
    if not received_hash:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing hash")

    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected_hash, received_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bad hash")

    # Дополнительно — проверка возраста
    auth_date = int(parsed.get("auth_date", "0"))
    if auth_date == 0 or time.time() - auth_date > INIT_DATA_MAX_AGE_SECONDS:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Init data expired")

    user_json = parsed.get("user")
    if user_json:
        try:
            parsed["user"] = json.loads(user_json)
        except json.JSONDecodeError:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bad user JSON") from None

    return parsed


async def get_current_user_id(
    authorization: str | None = Header(default=None),
) -> int:
    """Извлечь telegram_id из заголовка `Authorization: tma <initData>`.

    В env=dev дополнительно принимаем `Authorization: dev <telegram_id>` —
    чтобы тестировать miniapp в браузере без полноценной Telegram-обвязки.
    """
    if not authorization:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing Authorization header")

    auth = authorization.strip()
    lower = auth.lower()

    if lower.startswith("dev ") and settings.env == "dev":
        try:
            return int(auth[4:].strip())
        except ValueError:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Bad dev user id") from None

    if not lower.startswith("tma "):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Expected 'Authorization: tma <initData>'"
        )

    init_data = auth[4:].strip()
    parsed = verify_init_data(init_data, settings.bot_token)
    user = parsed.get("user") or {}
    user_id = user.get("id") if isinstance(user, dict) else None
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No user id in init data")
    return int(user_id)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Сессия БД на один HTTP-запрос с авто-commit/rollback.

    Без явного commit() все PATCH делали flush() и тихо откатывались
    при закрытии сессии — настройки не сохранялись.
    """
    async with SessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


CurrentUserId = Depends(get_current_user_id)
DBSession = Depends(get_db)
