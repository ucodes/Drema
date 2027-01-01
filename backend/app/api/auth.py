"""Авторизация Mini App через Telegram WebApp initData (проверка подписи HMAC-SHA256)."""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import User
from app.services.accounts import get_or_create_user

MAX_AGE_SEC = 7 * 24 * 3600


class InitDataError(ValueError):
    pass


def validate_init_data(init_data: str, bot_token: str, max_age: int = MAX_AGE_SEC, now: float | None = None) -> dict:
    """Проверка по документации Telegram: secret = HMAC_SHA256("WebAppData", bot_token)."""
    if not init_data:
        raise InitDataError("empty init data")
    data = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=False))
    received = data.pop("hash", None)
    if not received:
        raise InitDataError("no hash")
    check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    calculated = hmac.new(secret, check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(calculated, received):
        raise InitDataError("bad signature")
    auth_date = int(data.get("auth_date", "0"))
    if max_age and (now or time.time()) - auth_date > max_age:
        raise InitDataError("init data expired")
    if "user" not in data:
        raise InitDataError("no user")
    data["user"] = json.loads(data["user"])
    return data


async def current_user(
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session, scope="function"),
) -> User:
    if authorization and authorization.lower().startswith("tma "):
        try:
            data = validate_init_data(authorization[4:], settings.bot_token)
        except InitDataError as e:
            raise HTTPException(status_code=401, detail=str(e)) from e
        tg = data["user"]
        user, _ = await get_or_create_user(session, int(tg["id"]), tg.get("first_name", ""), tg.get("username"))
        return user
    if settings.debug and settings.dev_auth_user_id:
        user, _ = await get_or_create_user(session, settings.dev_auth_user_id, "Разработчик")
        return user
    raise HTTPException(status_code=401, detail="Откройте приложение из Telegram")
