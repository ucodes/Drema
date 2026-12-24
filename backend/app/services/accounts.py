"""Пользователи, дети (дневники), участники."""
from __future__ import annotations

import secrets
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.domain import ChildProfile
from app.models import DEFAULT_NOTIFY, Child, Membership, SleepSession, User


def _ref_code() -> str:
    return secrets.token_urlsafe(6).replace("-", "a").replace("_", "b")[:8]


async def get_or_create_user(session: AsyncSession, tg_id: int, first_name: str = "",
                             username: str | None = None) -> tuple[User, bool]:
    user = await session.get(User, tg_id)
    if user is not None:
        changed = False
        if first_name and user.first_name != first_name:
            user.first_name = first_name
            changed = True
        if username != user.username and username is not None:
            user.username = username
            changed = True
        if changed:
            await session.flush()
        return user, False
    user = User(id=tg_id, first_name=first_name or "", username=username, referral_code=_ref_code(), prefs={})
    session.add(user)
    await session.flush()
    return user, True


async def user_children(session: AsyncSession, user_id: int) -> list[tuple[Child, Membership]]:
    rows = await session.execute(
        select(Child, Membership)
        .join(Membership, Membership.child_id == Child.id)
        .where(Membership.user_id == user_id)
        .order_by(Membership.joined_at)
    )
    return [(c, m) for c, m in rows.all()]


async def get_membership(session: AsyncSession, child_id: int, user_id: int) -> Membership | None:
    return (await session.execute(
        select(Membership).where(Membership.child_id == child_id, Membership.user_id == user_id)
    )).scalar_one_or_none()


async def get_active_child(session: AsyncSession, user: User) -> Child | None:
    if user.active_child_id:
        m = await get_membership(session, user.active_child_id, user.id)
        if m is not None:
            return await session.get(Child, user.active_child_id)
    kids = await user_children(session, user.id)
    if kids:
        user.active_child_id = kids[0][0].id
        await session.flush()
        return kids[0][0]
    return None


async def create_child(session: AsyncSession, user: User, *, name: str | None, gender: str | None,
                       birth_date: date | None, timezone: str = "Europe/Moscow", city: str | None = None,
                       goals: list | None = None, bedtime: tuple[int, int] | None = None,
                       wake: tuple[int, int] | None = None, due_date: date | None = None) -> Child:
    child = Child(
        name=name, gender=gender, birth_date=birth_date, due_date=due_date, timezone=timezone, city=city,
        goals=goals or [], regime={},
        bedtime_from=bedtime[0] if bedtime else None, bedtime_to=bedtime[1] if bedtime else None,
        wake_from=wake[0] if wake else None, wake_to=wake[1] if wake else None,
        created_by_id=user.id,
    )
    session.add(child)
    await session.flush()
    session.add(Membership(child_id=child.id, user_id=user.id, role="creator", notify=dict(DEFAULT_NOTIFY)))
    user.active_child_id = child.id
    await session.flush()
    return child


async def child_members(session: AsyncSession, child_id: int) -> list[tuple[User, Membership]]:
    rows = await session.execute(
        select(User, Membership).join(Membership, Membership.user_id == User.id)
        .where(Membership.child_id == child_id).order_by(Membership.joined_at)
    )
    return [(u, m) for u, m in rows.all()]


async def tracking_days(session: AsyncSession, child_id: int) -> int:
    first = (await session.execute(
        select(func.min(SleepSession.start_at)).where(SleepSession.child_id == child_id)
    )).scalar_one_or_none()
    if first is None:
        return 0
    from app.core.timeutil import utcnow

    return max(0, (utcnow() - first).days)


def profile_of(child: Child, days_tracked: int = 0) -> ChildProfile:
    return ChildProfile(
        birth_date=child.birth_date, tz=child.timezone, due_date=child.due_date, gender=child.gender,
        name=child.name, bedtime_from=child.bedtime_from, bedtime_to=child.bedtime_to,
        wake_from=child.wake_from, wake_to=child.wake_to, regime=dict(child.regime or {}),
        tracking_days=days_tracked,
    )


def notify_settings(m: Membership | None) -> dict:
    data = dict(DEFAULT_NOTIFY)
    if m is not None and m.notify:
        data.update(m.notify)
    return data
