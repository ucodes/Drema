"""Подписка: пробный период, Telegram Stars, рефералы."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.timeutil import utcnow
from app.models import Child, Referral, Subscription, User


def plans() -> dict[str, dict]:
    return {
        "month": {"days": 30, "stars": settings.price_month_stars, "title": "Дрёма на месяц"},
        "year": {"days": 365, "stars": settings.price_year_stars, "title": "Дрёма на год"},
    }


async def active_until(session: AsyncSession, user_id: int) -> datetime | None:
    return (await session.execute(
        select(func.max(Subscription.ends_at)).where(Subscription.user_id == user_id)
    )).scalar_one_or_none()


async def current_plan(session: AsyncSession, user_id: int) -> Subscription | None:
    now = utcnow()
    return (await session.execute(
        select(Subscription).where(Subscription.user_id == user_id, Subscription.ends_at > now)
        .order_by(Subscription.ends_at.desc()).limit(1)
    )).scalar_one_or_none()


async def ensure_trial(session: AsyncSession, user: User) -> Subscription | None:
    exists = (await session.execute(select(Subscription.id).where(Subscription.user_id == user.id).limit(1))).first()
    if exists:
        return None
    now = utcnow()
    sub = Subscription(user_id=user.id, plan="trial", starts_at=now, ends_at=now + timedelta(days=settings.trial_days))
    session.add(sub)
    await session.flush()
    return sub


async def extend(session: AsyncSession, user_id: int, plan: str, days: int, stars: int | None = None,
                 charge_id: str | None = None) -> Subscription:
    now = utcnow()
    until = await active_until(session, user_id)
    start = until if until and until > now else now
    sub = Subscription(user_id=user_id, plan=plan, starts_at=start, ends_at=start + timedelta(days=days),
                       stars=stars, charge_id=charge_id)
    session.add(sub)
    await session.flush()
    return sub


def is_unlimited(user_id: int) -> bool:
    """ADMIN_IDS и FREE_IDS пользуются всем бесплатно и бессрочно."""
    return user_id in settings.admins or user_id in settings.free_users


async def is_premium_user(session: AsyncSession, user_id: int) -> bool:
    if is_unlimited(user_id):
        return True
    until = await active_until(session, user_id)
    return bool(until and until > utcnow())


async def is_premium_child(session: AsyncSession, child: Child) -> bool:
    """Доступ дневника = подписка его создателя."""
    return await is_premium_user(session, child.created_by_id)


async def days_left(session: AsyncSession, user_id: int) -> int | None:
    """Сколько дней доступа осталось; None — доступ бессрочный."""
    if is_unlimited(user_id):
        return None
    until = await active_until(session, user_id)
    if not until:
        return 0
    secs = (until - utcnow()).total_seconds()
    return max(0, int((secs + 86399) // 86400))


async def register_referral(session: AsyncSession, referred: User, code: str) -> User | None:
    if referred.referred_by_id:
        return None
    referrer = (await session.execute(select(User).where(User.referral_code == code))).scalar_one_or_none()
    if referrer is None or referrer.id == referred.id:
        return None
    referred.referred_by_id = referrer.id
    session.add(Referral(referrer_id=referrer.id, referred_id=referred.id))
    await session.flush()
    return referrer


async def reward_referral(session: AsyncSession, referred: User) -> int | None:
    """+N дней пригласившей, когда приглашённая завершила онбординг. Возвращает id пригласившей."""
    ref = (await session.execute(
        select(Referral).where(Referral.referred_id == referred.id, Referral.rewarded.is_(False))
    )).scalar_one_or_none()
    if ref is None:
        return None
    ref.rewarded = True
    await extend(session, ref.referrer_id, "referral", settings.referral_bonus_days)
    return ref.referrer_id
