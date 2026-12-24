"""Отметки сна и «контекст ребёнка» — общий для бота, API и планировщика."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import classify
from app.core.domain import SHORT_WAKING_MIN, ChildProfile, Sleep, Waking
from app.core.norms import Norm, norm_for
from app.core.schedule import (
    SleepState,
    Suggestion,
    current_state,
    effective_windows,
    expected_awake_day,
    next_sleep,
    personal_windows,
    plan_day,
    typical_nap_minutes,
)
from app.core.stats import DayStats, build_days
from app.core.timeutil import local_date, local_minutes, minutes_between, to_local, utcnow
from app.models import Child, NightWaking, SleepSession, SpecialDay
from app.services.accounts import profile_of, tracking_days

CONTEXT_DAYS = 21


def to_domain(s: SleepSession) -> Sleep:
    return Sleep(
        id=s.id, start=s.start_at, end=s.end_at, kind=s.kind, settle_start=s.settle_start_at,
        wakings=[Waking(id=w.id, start=w.start_at, end=w.end_at, short=w.short) for w in s.wakings],
    )


async def load_sleeps(session: AsyncSession, child_id: int, since: datetime) -> list[SleepSession]:
    q = (
        select(SleepSession)
        .where(SleepSession.child_id == child_id)
        .where(or_(SleepSession.start_at >= since, SleepSession.end_at.is_(None),
                   SleepSession.end_at >= since))
        .order_by(SleepSession.start_at.nulls_last())
    )
    return list((await session.execute(q)).scalars().all())


async def is_special_day(session: AsyncSession, child: Child, now: datetime) -> list[str]:
    today = local_date(now, child.timezone)
    rows = await session.execute(
        select(SpecialDay.kind).where(SpecialDay.child_id == child.id,
                                      SpecialDay.on_date.in_([today, today - timedelta(days=1)]))
    )
    return [r for (r,) in rows.all()]


@dataclass
class ChildContext:
    child: Child
    profile: ChildProfile
    norm: Norm
    now: datetime
    sleeps: list[Sleep]
    days: list[DayStats]
    personal: dict[str, int] | None
    windows: dict[str, int]
    bed: tuple[int, int]
    wake: tuple[int, int]
    state: SleepState
    suggestion: Suggestion | None
    special: list[str] = field(default_factory=list)
    nap_len: int = 60

    @property
    def tz(self) -> str:
        return self.child.timezone

    @property
    def looking(self) -> bool:
        """Режим «присматриваюсь» (первые 3 дня)."""
        return self.profile.tracking_days < classify.LOOKING_DAYS

    def classify_start(self, at: datetime) -> str:
        return classify.classify_start(local_minutes(at, self.tz), self.bed, self.wake)

    def plan(self) -> list[dict]:
        return plan_day(self.state, self.profile, self.norm, self.windows, self.bed, self.now, self.nap_len)

    def expected_awake(self) -> int:
        return expected_awake_day(self.days, self.norm)

    def awake_today(self) -> float:
        """Бодрствование с утреннего подъёма до сейчас (без ночи)."""
        if self.state.day_wake is None:
            return 0.0
        naps = sum(min(n.gross_minutes(self.now), minutes_between(n.start, self.now)) for n in self.state.naps_today)
        end = self.now
        if self.state.night_open and self.state.current is not None:
            end = self.state.current.start
        return max(0.0, minutes_between(self.state.day_wake, end) - naps)


async def build_context(session: AsyncSession, child: Child, now: datetime | None = None,
                        days_back: int = CONTEXT_DAYS) -> ChildContext:
    now = now or utcnow()
    rows = await load_sleeps(session, child.id, now - timedelta(days=days_back))
    sleeps = [to_domain(s) for s in rows]
    profile = profile_of(child, await tracking_days(session, child.id))
    norm = norm_for(child.birth_date, local_date(now, child.timezone), child.due_date)
    days = build_days(sleeps, child.timezone, now)
    bed_hist = [local_minutes(d.bedtime, child.timezone) for d in days if d.bedtime][-7:]
    wake_hist = [local_minutes(d.wake_at, child.timezone) for d in days][-7:]
    bed = classify.bedtime_range(profile, norm, bed_hist)
    wake = classify.wake_range(profile, norm, wake_hist)
    personal = personal_windows(days, norm)
    special = await is_special_day(session, child, now)
    windows = effective_windows(norm, personal, bool(special))
    state = current_state(sleeps, now)
    nap_len = typical_nap_minutes(days)
    sugg = next_sleep(state, profile, norm, windows, bed, now, "personal" if personal else "norm", nap_len)
    return ChildContext(child, profile, norm, now, sleeps, days, personal, windows, bed, wake, state, sugg,
                        special, nap_len)


# ---------------- действия ----------------

@dataclass
class ActionResult:
    kind: str  # fell | woke | night_waking | fell_again | settle | short | night_end | evening | noop
    sleep: SleepSession | None = None
    waking: NightWaking | None = None
    prev_awake_min: float | None = None
    settle_min: float | None = None
    duration_min: float | None = None
    night_started: bool = False
    night_ended: bool = False
    offer_evening: bool = False
    message: str | None = None


async def _open_sleep(session: AsyncSession, child_id: int) -> SleepSession | None:
    return (await session.execute(
        select(SleepSession).where(SleepSession.child_id == child_id, SleepSession.start_at.is_not(None),
                                   SleepSession.end_at.is_(None))
        .order_by(SleepSession.start_at.desc()).limit(1)
    )).scalar_one_or_none()


async def _settling(session: AsyncSession, child_id: int) -> SleepSession | None:
    return (await session.execute(
        select(SleepSession).where(SleepSession.child_id == child_id, SleepSession.start_at.is_(None))
        .order_by(SleepSession.settle_start_at.desc()).limit(1)
    )).scalar_one_or_none()


async def _last_finished(session: AsyncSession, child_id: int, before: datetime) -> SleepSession | None:
    return (await session.execute(
        select(SleepSession).where(SleepSession.child_id == child_id, SleepSession.end_at.is_not(None),
                                   SleepSession.end_at <= before)
        .order_by(SleepSession.end_at.desc()).limit(1)
    )).scalar_one_or_none()


async def start_settling(session: AsyncSession, ctx: ChildContext, user_id: int, at: datetime,
                         source: str = "bot") -> ActionResult:
    if await _open_sleep(session, ctx.child.id):
        return ActionResult("noop", message="Малыш уже спит. Сначала отметьте пробуждение.")
    existing = await _settling(session, ctx.child.id)
    if existing:
        return ActionResult("settle", sleep=existing)
    s = SleepSession(wakings=[], child_id=ctx.child.id, settle_start_at=at, kind=ctx.classify_start(at), source=source,
                     created_by_id=user_id)
    session.add(s)
    await session.flush()
    return ActionResult("settle", sleep=s)


async def fall_asleep(session: AsyncSession, ctx: ChildContext, user_id: int, at: datetime,
                      source: str = "bot", kind_hint: str | None = None) -> ActionResult:
    open_s = await _open_sleep(session, ctx.child.id)
    if open_s is not None:
        w = next((w for w in open_s.wakings if w.end_at is None), None)
        if open_s.kind == "night" and w is not None:
            return await fall_again(session, ctx, user_id, at)
        return ActionResult("noop", sleep=open_s, message="Уже отмечено, что малыш спит.")
    s = await _settling(session, ctx.child.id)
    if s is None:
        s = SleepSession(wakings=[], child_id=ctx.child.id, source=source, created_by_id=user_id)
        session.add(s)
    elif s.settle_start_at and s.settle_start_at > at:
        s.settle_start_at = at
    s.start_at = at
    s.kind = kind_hint or ctx.classify_start(at)
    prev = await _last_finished(session, ctx.child.id, at)
    await session.flush()
    res = ActionResult("fell", sleep=s)
    if prev is not None:
        res.prev_awake_min = minutes_between(prev.end_at, at)
    if s.settle_start_at:
        res.settle_min = minutes_between(s.settle_start_at, at)
    res.night_started = s.kind == "night"
    return res


async def wake_up(session: AsyncSession, ctx: ChildContext, user_id: int, at: datetime,
                  force_morning: bool = False) -> ActionResult:
    s = await _open_sleep(session, ctx.child.id)
    if s is None:
        settling = await _settling(session, ctx.child.id)
        if settling is not None:
            await session.delete(settling)
            await session.flush()
            return ActionResult("noop", message="Укладывание отменено — малыш не уснул.")
        return ActionResult("noop", message="Начало сна не отмечено. Напишите, например: «уснул в 14:20».")
    if s.kind != "night":
        s.end_at = max(at, s.start_at)
        await session.flush()
        return ActionResult("woke", sleep=s, duration_min=minutes_between(s.start_at, s.end_at))

    # ночь
    open_w = next((w for w in s.wakings if w.end_at is None), None)
    local_min = local_minutes(at, ctx.tz)
    morning = force_morning or classify.is_morning_zone(local_min, ctx.wake)
    if open_w is not None:
        # второе «Проснулся» подряд — ночь закончилась в момент пробуждения
        s.end_at = open_w.start_at
        await session.delete(open_w)
        await session.flush()
        await session.refresh(s, ["wakings"])
        return ActionResult("night_end", sleep=s, night_ended=True, duration_min=minutes_between(s.start_at, s.end_at))
    gross = minutes_between(s.start_at, at)
    if morning:
        s.end_at = max(at, s.start_at)
        await session.flush()
        return ActionResult("night_end", sleep=s, night_ended=True, duration_min=gross)
    w = NightWaking(sleep_id=s.id, start_at=at, short=False)
    session.add(w)
    await session.flush()
    await session.refresh(s, ["wakings"])
    offer = classify.offer_evening_nap(gross, local_min, ctx.profile.tracking_days)
    return ActionResult("night_waking", sleep=s, waking=w, duration_min=gross, offer_evening=offer)


async def fall_again(session: AsyncSession, ctx: ChildContext, user_id: int, at: datetime) -> ActionResult:
    s = await _open_sleep(session, ctx.child.id)
    if s is None:
        return await fall_asleep(session, ctx, user_id, at)
    w = next((w for w in s.wakings if w.end_at is None), None)
    if w is None:
        return ActionResult("noop", sleep=s, message="Малыш и так спит 🙂")
    w.end_at = max(at, w.start_at)
    await session.flush()
    return ActionResult("fell_again", sleep=s, waking=w, duration_min=minutes_between(w.start_at, w.end_at))


async def short_waking(session: AsyncSession, ctx: ChildContext, user_id: int, at: datetime) -> ActionResult:
    s = await _open_sleep(session, ctx.child.id)
    if s is None:
        return ActionResult("noop", message="Сейчас сон не идёт — нечего отмечать.")
    w = NightWaking(sleep_id=s.id, start_at=at - timedelta(minutes=SHORT_WAKING_MIN), end_at=at, short=True)
    session.add(w)
    await session.flush()
    await session.refresh(s, ["wakings"])
    return ActionResult("short", sleep=s, waking=w)


async def end_night_as_morning(session: AsyncSession, child_id: int, sleep_id: int) -> ActionResult:
    """«Это уже утро»: открытое пробуждение превращается в утренний подъём."""
    s = await session.get(SleepSession, sleep_id)
    if s is None or s.child_id != child_id or s.kind != "night":
        return ActionResult("noop", message="Запись не найдена.")
    open_w = next((w for w in s.wakings if w.end_at is None), None)
    if open_w is not None:
        s.end_at = open_w.start_at
        await session.delete(open_w)
    elif s.end_at is None:
        s.end_at = utcnow()
    await session.flush()
    await session.refresh(s, ["wakings"])
    return ActionResult("night_end", sleep=s, night_ended=True, duration_min=minutes_between(s.start_at, s.end_at))


async def mark_evening(session: AsyncSession, child_id: int, sleep_id: int) -> ActionResult:
    """«Это был вечерний сон»: ночь → вечерний сон, заканчивается в момент пробуждения."""
    s = await session.get(SleepSession, sleep_id)
    if s is None or s.child_id != child_id:
        return ActionResult("noop", message="Запись не найдена.")
    open_w = next((w for w in s.wakings if w.end_at is None), None)
    if open_w is not None:
        s.end_at = open_w.start_at
    elif s.wakings:
        s.end_at = s.wakings[-1].start_at
    s.kind = "evening"
    for w in list(s.wakings):
        await session.delete(w)
    await session.flush()
    await session.refresh(s, ["wakings"])
    return ActionResult("evening", sleep=s, duration_min=minutes_between(s.start_at, s.end_at or utcnow()))


async def adjust_time(session: AsyncSession, child_id: int, target: str, obj_id: int, at: datetime) -> str | None:
    """Исправить время отметки. target: start | end | settle | wstart | wend. Возвращает ошибку или None."""
    now = utcnow()
    if at > now + timedelta(minutes=1):
        return "Время не может быть в будущем."
    if target in ("wstart", "wend"):
        w = await session.get(NightWaking, obj_id)
        if w is None:
            return "Запись не найдена."
        s = await session.get(SleepSession, w.sleep_id)
        if s is None or s.child_id != child_id:
            return "Запись не найдена."
        if target == "wstart":
            if s.start_at and at < s.start_at:
                return "Пробуждение не может быть раньше начала сна."
            w.start_at = at
        else:
            if at < w.start_at:
                return "Нельзя уснуть раньше, чем проснулся."
            w.end_at = at
        await session.flush()
        return None
    s = await session.get(SleepSession, obj_id)
    if s is None or s.child_id != child_id:
        return "Запись не найдена."
    if target == "start":
        if s.end_at and at >= s.end_at:
            return "Начало сна должно быть раньше пробуждения."
        s.start_at = at
        if s.settle_start_at and s.settle_start_at > at:
            s.settle_start_at = at
    elif target == "end":
        if s.start_at and at <= s.start_at:
            return "Пробуждение должно быть позже начала сна."
        s.end_at = at
    elif target == "settle":
        if s.start_at and at > s.start_at:
            return "Укладывание начинается до засыпания."
        s.settle_start_at = at
    await session.flush()
    return None


async def undo(session: AsyncSession, child_id: int, what: str, obj_id: int) -> str:
    """Отменить отметку. what: start | end | settle | waking | again | night_end."""
    if what in ("waking", "again"):
        w = await session.get(NightWaking, obj_id)
        if w is None:
            return "Уже отменено."
        s = await session.get(SleepSession, w.sleep_id)
        if s is None or s.child_id != child_id:
            return "Уже отменено."
        if what == "waking":
            await session.delete(w)
            msg = "Пробуждение отменено."
        else:
            w.end_at = None
            msg = "Отменено: малыш снова не спит."
        await session.flush()
        # удалённое пробуждение остаётся в загруженной коллекции до её обновления
        await session.refresh(s, ["wakings"])
        return msg
    s = await session.get(SleepSession, obj_id)
    if s is None or s.child_id != child_id:
        return "Уже отменено."
    if what == "settle":
        await session.delete(s)
        msg = "Укладывание отменено."
    elif what == "start":
        if s.settle_start_at:
            s.start_at = None
            msg = "Отменено. Укладывание продолжается."
        else:
            await session.delete(s)
            msg = "Отметка сна отменена."
    elif what in ("end", "night_end"):
        s.end_at = None
        msg = "Отменено: малыш снова спит."
    else:
        msg = "Не получилось отменить."
    await session.flush()
    return msg


class SleepOverlap(ValueError):
    """Новый/изменённый сон пересекается с уже записанным."""

    def __init__(self, existing: SleepSession):
        self.existing = existing
        super().__init__("sleep overlaps")

    def message(self, tzname: str) -> str:
        e = self.existing
        a = to_local(e.start_at, tzname).strftime("%d.%m %H:%M")
        b = to_local(e.end_at, tzname).strftime("%H:%M") if e.end_at else "сейчас"
        return f"Пересекается с уже записанным сном {a}–{b}. Поправьте время или удалите старую запись."


async def find_overlap(session: AsyncSession, child_id: int, start: datetime, end: datetime | None,
                       exclude_id: int | None = None) -> SleepSession | None:
    """Сон ребёнка, пересекающийся с [start, end) (открытый сон считается идущим до сих пор)."""
    now = utcnow()
    q = select(SleepSession).where(
        SleepSession.child_id == child_id,
        SleepSession.start_at.is_not(None),
        SleepSession.start_at < (end or now),
        or_(SleepSession.end_at.is_(None), SleepSession.end_at > start),
    )
    if exclude_id is not None:
        q = q.where(SleepSession.id != exclude_id)
    return (await session.execute(q.limit(1))).scalars().first()


async def add_sleep(session: AsyncSession, ctx: ChildContext, user_id: int, start: datetime, end: datetime | None,
                    kind: str | None = None, source: str = "text", settle_start: datetime | None = None) -> SleepSession:
    """Сон задним числом (текст, приложение, импорт). Пересечение с другим сном → SleepOverlap."""
    clash = await find_overlap(session, ctx.child.id, start, end)
    if clash is not None:
        raise SleepOverlap(clash)
    s = SleepSession(wakings=[], child_id=ctx.child.id, start_at=start, end_at=end, kind=kind or ctx.classify_start(start),
                     source=source, created_by_id=user_id, settle_start_at=settle_start)
    session.add(s)
    await session.flush()
    return s


async def delete_sleep(session: AsyncSession, child_id: int, sleep_id: int) -> bool:
    res = await session.execute(
        delete(SleepSession).where(SleepSession.id == sleep_id, SleepSession.child_id == child_id)
    )
    return (res.rowcount or 0) > 0


async def last_mark_at(session: AsyncSession, child_id: int) -> datetime | None:
    row = (await session.execute(
        select(SleepSession.start_at, SleepSession.end_at, SleepSession.settle_start_at)
        .where(SleepSession.child_id == child_id)
        .order_by(SleepSession.created_at.desc()).limit(1)
    )).first()
    if row is None:
        return None
    vals = [v for v in row if v is not None]
    return max(vals) if vals else None
