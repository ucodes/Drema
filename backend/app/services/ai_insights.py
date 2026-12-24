"""Точка расширения: AI-разбор «Почему не засыпает?» и AI-советы.

Отдельный сервис получает обезличенный пакет данных (build_analysis_payload) и возвращает советы.
Подключение: реализовать InsightProvider и вызвать его из API/бота.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.norms import corrected_age_days
from app.core.stats import weekly_stats
from app.core.timeutil import local_date
from app.models import Child
from app.services.sleep_service import build_context


class InsightProvider(Protocol):
    async def analyze(self, payload: dict) -> list[str]: ...


async def build_analysis_payload(session: AsyncSession, child: Child, days: int = 14) -> dict:
    """Обезличенные данные для анализа: без имени и Telegram-идентификаторов."""
    ctx = await build_context(session, child, days_back=days + 2)
    stats = weekly_stats(ctx.sleeps, ctx.tz, ctx.now, ctx.norm, days_back=min(days, 14))
    today = local_date(ctx.now, ctx.tz)
    return {
        "age_days": corrected_age_days(child.birth_date, child.due_date, today),
        "special_days": ctx.special,
        "goals": child.goals,
        "windows_personal": ctx.personal,
        "windows_effective": ctx.windows,
        "stats": {k: stats[k] for k in ("cards", "sleep_by_day", "settle_by_day", "windows_table", "night", "regime")},
        "sleeps": [
            {"start": s.start.isoformat() if s.start else None, "end": s.end.isoformat() if s.end else None,
             "kind": s.kind, "settle_min": s.settle_minutes(), "wakings": len(s.wakings)}
            for s in ctx.sleeps if s.start and s.start >= ctx.now - timedelta(days=days)
        ],
    }
