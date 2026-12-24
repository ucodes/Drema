"""Фоновые задачи бота: подсказки (очередь в БД) и обновление закрепа по таймеру."""
from __future__ import annotations

import logging
from datetime import timedelta

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.bot.instance import get_bot
from app.config import settings
from app.core.hints import compute_hints, is_quiet
from app.core.timeutil import local_minutes, utcnow
from app.db import session_scope
from app.models import Child, Membership, Notification, User
from app.services.accounts import notify_settings
from app.services.notify import update_pin
from app.services.sleep_service import build_context, last_mark_at
from app.services.subscription import is_premium_child

log = logging.getLogger(__name__)


async def plan_hints() -> None:
    """Раз в минуту: посчитать подсказки для каждого участника и положить в очередь (dedupe по ключу)."""
    now = utcnow()
    async with session_scope() as s:
        children = (await s.execute(select(Child))).scalars().all()
        for child in children:
            if not await is_premium_child(s, child):
                continue  # подсказки — по подписке
            members = (await s.execute(
                select(User, Membership).join(Membership, Membership.user_id == User.id)
                .where(Membership.child_id == child.id)
            )).all()
            if not members:
                continue
            ctx = await build_context(s, child, now)
            last = await last_mark_at(s, child.id)
            for user, m in members:
                if user.notify_all_off or not user.onboarding_done:
                    continue
                hints = compute_hints(
                    state=ctx.state, suggestion=ctx.suggestion, norm=ctx.norm, now=now, tzname=ctx.tz,
                    notify=notify_settings(m), special_day=bool(ctx.special), child_id=child.id, user_id=user.id,
                    wake_range=ctx.wake, last_mark_at=last, windows=ctx.windows,
                )
                for h in hints:
                    stmt = pg_insert(Notification).values(
                        child_id=child.id, user_id=user.id, kind=h.kind, due_at=h.due_at, dedupe_key=h.dedupe_key,
                        payload={"text": h.text},
                    ).on_conflict_do_nothing(index_elements=["dedupe_key"])
                    await s.execute(stmt)


async def send_due() -> None:
    """Отправить созревшие уведомления с учётом тихих часов. Устаревшие (> 30 мин) — отменить."""
    now = utcnow()
    bot = get_bot()
    async with session_scope() as s:
        rows = (await s.execute(
            select(Notification, User, Child)
            .join(User, User.id == Notification.user_id)
            .join(Child, Child.id == Notification.child_id)
            .where(Notification.sent_at.is_(None), Notification.cancelled.is_(False), Notification.due_at <= now)
            .order_by(Notification.due_at).limit(200)
        )).all()
        for n, user, child in rows:
            if now - n.due_at > timedelta(minutes=30) or user.notify_all_off:
                n.cancelled = True
                continue
            if is_quiet(local_minutes(now, child.timezone), user.quiet_hours):
                n.cancelled = True  # в тихие часы не пишем и не догоняем утром
                continue
            prefix = f"<b>{child.name}</b> · " if child.name and user.active_child_id != child.id else ""
            try:
                await bot.send_message(user.id, prefix + n.payload.get("text", ""))
                n.sent_at = now
            except TelegramRetryAfter:
                break
            except (TelegramForbiddenError, TelegramBadRequest) as e:
                log.info("notify %s failed: %s", user.id, e)
                n.cancelled = True


async def hints_tick() -> None:
    try:
        await plan_hints()
        await send_due()
    except Exception:  # noqa: BLE001
        log.exception("hints tick failed")


async def pins_tick() -> None:
    """Обновить закрепы (время «спит уже …» меняется) — не чаще лимита на чат."""
    try:
        async with session_scope() as s:
            users = (await s.execute(
                select(User).where(User.onboarding_done.is_(True), User.active_child_id.is_not(None))
            )).scalars().all()
            for user in users:
                await update_pin(s, user)
    except Exception:  # noqa: BLE001
        log.exception("pins tick failed")


def create_scheduler() -> AsyncIOScheduler:
    sch = AsyncIOScheduler(timezone="UTC")
    sch.add_job(hints_tick, "interval", seconds=settings.hints_tick_seconds, max_instances=1, coalesce=True)
    sch.add_job(pins_tick, "interval", minutes=settings.pin_tick_minutes, max_instances=1, coalesce=True)
    return sch
