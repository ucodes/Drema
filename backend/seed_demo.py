"""Демо-данные: ребёнок «Developer Kid» (мальчик, 3 месяца) и 30 дней записей.

Запуск:
    docker compose exec api python seed_demo.py --user-id <ваш Telegram id>
    # локально без Telegram (DEBUG=true, DEV_AUTH_USER_ID=1):
    python seed_demo.py --user-id 1
"""
from __future__ import annotations

import argparse
import asyncio
import sys

from sqlalchemy import select

from app.config import settings
from app.core.timeutil import utcnow
from app.db import session_scope
from app.demo.generator import generate
from app.models import CareEvent, Child, GrowthRecord, Membership, NightWaking, Note, SleepSession, SpecialDay
from app.services.accounts import create_child, get_or_create_user
from app.services.subscription import ensure_trial

DEMO_NAME = "Developer Kid"
TZ = "Europe/Moscow"


async def seed(user_id: int, days: int, seed_value: int) -> None:
    now = utcnow()
    data = generate(now, TZ, days=days, seed=seed_value)
    async with session_scope() as s:
        user, _ = await get_or_create_user(s, user_id, "Демо")
        # удалить прежнего демо-ребёнка этого пользователя
        old = (await s.execute(
            select(Child).join(Membership, Membership.child_id == Child.id)
            .where(Membership.user_id == user_id, Child.name == DEMO_NAME)
        )).scalars().all()
        for c in old:
            if user.active_child_id == c.id:
                user.active_child_id = None
            await s.delete(c)
        await s.flush()

        child = await create_child(s, user, name=DEMO_NAME, gender="m", birth_date=data.birth, timezone=TZ,
                                   city="Москва", goals=["when", "regime"], bedtime=(20 * 60, 21 * 60),
                                   wake=(8 * 60 + 30, 10 * 60))
        user.onboarding_done = True
        await ensure_trial(s, user)

        for sl in data.sleeps:
            row = SleepSession(child_id=child.id, kind=sl.kind, settle_start_at=sl.settle_start, start_at=sl.start,
                               end_at=sl.end, source="seed", created_by_id=user.id, wakings=[])
            s.add(row)
            await s.flush()
            for w in sl.wakings:
                s.add(NightWaking(sleep_id=row.id, start_at=w.start, end_at=w.end, short=w.short))
        for c in data.care:
            s.add(CareEvent(child_id=child.id, type=c["type"], start_at=c["start"], end_at=c["end"],
                            created_by_id=user.id, data={}))
        for g in data.growth:
            s.add(GrowthRecord(child_id=child.id, **g))
        for n in data.notes:
            s.add(Note(child_id=child.id, author_id=user.id, **n))
        for sp in data.special:
            s.add(SpecialDay(child_id=child.id, **sp))
        await s.flush()
        print(f"✔ {DEMO_NAME}: child_id={child.id}, снов: {len(data.sleeps)}, записей ухода: {len(data.care)}")
        print(f"  Пользователь {user_id} — откройте Mini App ({settings.webapp_url}) → «Статистика».")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # консоль Windows (cp1252) не печатает ✔ и кириллицу
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--user-id", type=int, default=settings.dev_auth_user_id,
                   help="Telegram id владельца (по умолчанию DEV_AUTH_USER_ID)")
    p.add_argument("--days", type=int, default=30)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    if not args.user_id:
        p.error("укажите --user-id (ваш Telegram id) или DEV_AUTH_USER_ID")
    asyncio.run(seed(args.user_id, args.days, args.seed))


if __name__ == "__main__":
    main()
