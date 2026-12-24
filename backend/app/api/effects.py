"""Побочные эффекты изменений из Mini App: тихие сообщения семье и обновление закрепов."""
from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Child, User

log = logging.getLogger(__name__)


async def after_change(session: AsyncSession, child: Child, user: User, family_text: str | None = None) -> None:
    try:
        from app.services.notify import notify_family, refresh_child_pins

        if family_text:
            await notify_family(session, child, user.id, f"{user.first_name or 'Семья'}: {family_text}")
        await refresh_child_pins(session, child)
    except Exception:  # noqa: BLE001 — Telegram недоступен / токен не задан: API работает дальше
        log.warning("side effects failed", exc_info=True)
