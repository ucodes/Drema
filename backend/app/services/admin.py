"""Статистика сервиса для владельца (ADMIN_IDS).

Только счётчики и учётные записи. Имена детей и записи дневников сюда намеренно не попадают.
"""
from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import distinct, func, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.timeutil import local_date, local_dt, tz, utcnow
from app.models import CareEvent, Child, Membership, Referral, SleepSession, Subscription, User

PAID_PLANS = ("month", "year")
SERIES_DAYS = 30
# Импорт и демо-данные — не активность пользователя
PASSIVE_SOURCES = ("import", "seed")


def _marks():
    """Кто и когда сделал отметку сна или ухода (по времени записи, а не самого события)."""
    return union_all(
        select(SleepSession.created_by_id.label("user_id"), SleepSession.created_at.label("at"))
        .where(SleepSession.created_by_id.is_not(None), SleepSession.source.not_in(PASSIVE_SOURCES)),
        select(CareEvent.created_by_id.label("user_id"), CareEvent.created_at.label("at"))
        .where(CareEvent.created_by_id.is_not(None)),
    ).subquery("marks")


async def _scalar(s: AsyncSession, stmt) -> int:
    return int((await s.execute(stmt)).scalar() or 0)


def fill_days(counts: dict[date, int], last: date, days: int) -> list[dict]:
    """Ряд без пропусков: дни без событий — нули, а не дыры на графике."""
    first = last - timedelta(days=days - 1)
    return [{"date": (d := first + timedelta(days=i)).isoformat(), "value": counts.get(d, 0)} for i in range(days)]


async def _by_day(s: AsyncSession, at, value, since, zone: str) -> dict[date, int]:
    day = func.date(func.timezone(zone, at)).label("day")
    rows = await s.execute(select(day, value).where(at >= since).group_by("day"))
    return {d: int(n) for d, n in rows.all()}


async def overview(s: AsyncSession, tzname: str) -> dict:
    zone = tz(tzname).key
    now = utcnow()
    today = local_date(now, zone)
    # Календарные дни включая сегодняшний: «7 дней» = сегодня и шесть предыдущих, как на графиках
    since = {n: local_dt(today - timedelta(days=n - 1), 0, zone) for n in (1, 7, SERIES_DAYS)}
    marks = _marks()
    users = select(func.count()).select_from(User)

    async def active(n: int) -> int:
        return await _scalar(s, select(func.count(distinct(marks.c.user_id))).where(marks.c.at >= since[n]))

    total = await _scalar(s, users)
    with_diary = await _scalar(s, select(func.count(distinct(Membership.user_id))))
    marked = await _scalar(s, select(func.count(distinct(marks.c.user_id))))

    # Доступ: каждый пользователь ровно в одной группе; ADMIN_IDS и FREE_IDS важнее подписки
    admins = settings.admins
    gifted = settings.free_users - admins
    admin_count = await _scalar(s, users.where(User.id.in_(admins))) if admins else 0
    gift_count = await _scalar(s, users.where(User.id.in_(gifted))) if gifted else 0
    live = select(func.count(distinct(Subscription.user_id))).where(
        Subscription.ends_at > now, Subscription.user_id.not_in(admins | gifted))
    with_access = await _scalar(s, live)
    paid_now = await _scalar(s, live.where(Subscription.plan.in_(PAID_PLANS)))

    payment = Subscription.charge_id.is_not(None)
    by_plan = {p: (int(n), int(stars or 0)) for p, n, stars in (await s.execute(
        select(Subscription.plan, func.count(), func.sum(Subscription.stars)).where(payment)
        .group_by(Subscription.plan))).all()}
    payers = await _scalar(s, select(func.count(distinct(Subscription.user_id))).where(payment))
    stars_30d = await _scalar(s, select(func.sum(Subscription.stars)).where(
        payment, Subscription.created_at >= since[SERIES_DAYS]))

    members = select(func.count().label("n")).select_from(Membership).group_by(Membership.child_id).subquery()

    return {
        "timezone": zone,
        "users": {
            "total": total,
            "new_today": await _scalar(s, users.where(User.created_at >= since[1])),
            "new_7d": await _scalar(s, users.where(User.created_at >= since[7])),
            "new_30d": await _scalar(s, users.where(User.created_at >= since[SERIES_DAYS])),
            "expecting": await _scalar(s, users.where(User.expecting.is_(True), User.onboarding_done.is_(False))),
        },
        "active": {"today": await active(1), "d7": await active(7), "d30": await active(SERIES_DAYS)},
        "funnel": {"started": total, "with_diary": with_diary, "marked": marked, "paid": payers},
        "access": {"paid": paid_now, "trial": with_access - paid_now,
                   "free": total - admin_count - gift_count - with_access, "gift": gift_count, "admin": admin_count},
        "payments": {
            "count": sum(n for n, _ in by_plan.values()),
            "stars_total": sum(stars for _, stars in by_plan.values()),
            "stars_30d": stars_30d,
            "by_plan": {p: {"count": by_plan.get(p, (0, 0))[0], "stars": by_plan.get(p, (0, 0))[1]}
                        for p in PAID_PLANS},
        },
        "diaries": {
            "total": await _scalar(s, select(func.count()).select_from(Child)),
            "shared": await _scalar(s, select(func.count()).select_from(members).where(members.c.n > 1)),
        },
        "records": {
            "sleeps": await _scalar(s, select(func.count()).select_from(SleepSession)),
            "care": await _scalar(s, select(func.count()).select_from(CareEvent)),
        },
        "referrals": {
            "invited": await _scalar(s, select(func.count()).select_from(Referral)),
            "rewarded": await _scalar(s, select(func.count()).select_from(Referral).where(Referral.rewarded.is_(True))),
        },
        "new_by_day": fill_days(
            await _by_day(s, User.created_at, func.count(), since[SERIES_DAYS], zone), today, SERIES_DAYS),
        "active_by_day": fill_days(
            await _by_day(s, marks.c.at, func.count(distinct(marks.c.user_id)), since[SERIES_DAYS], zone),
            today, SERIES_DAYS),
    }


async def list_users(s: AsyncSession, limit: int, offset: int) -> dict:
    """Учётные записи, новые сверху."""
    now = utcnow()
    page = (await s.execute(
        select(User).order_by(User.created_at.desc(), User.id.desc()).limit(limit).offset(offset))).scalars().all()
    ids = [u.id for u in page]
    marks = _marks()
    diaries = dict((await s.execute(
        select(Membership.user_id, func.count()).where(Membership.user_id.in_(ids)).group_by(Membership.user_id)
    )).tuples().all())
    last_mark = dict((await s.execute(
        select(marks.c.user_id, func.max(marks.c.at)).where(marks.c.user_id.in_(ids)).group_by(marks.c.user_id)
    )).tuples().all())
    access = {uid: (until, paid) for uid, until, paid in (await s.execute(
        select(Subscription.user_id, func.max(Subscription.ends_at),
               func.bool_or(Subscription.plan.in_(PAID_PLANS)))
        .where(Subscription.user_id.in_(ids), Subscription.ends_at > now).group_by(Subscription.user_id)
    )).all()}

    def row(u: User) -> dict:
        until, paid = access.get(u.id, (None, False))
        kind = ("admin" if u.id in settings.admins else "gift" if u.id in settings.free_users
                else "paid" if paid else "trial" if until else "free")
        seen = last_mark.get(u.id)
        return {
            "id": u.id, "first_name": u.first_name, "username": u.username, "joined": u.created_at.isoformat(),
            "access": kind, "until": until.isoformat() if until and kind not in ("admin", "gift") else None,
            "diaries": diaries.get(u.id, 0), "last_mark": seen.isoformat() if seen else None,
        }

    return {"total": await _scalar(s, select(func.count()).select_from(User)), "users": [row(u) for u in page]}
