"""Вкладка «Сон»: шапка, большая кнопка, виджеты, записи сна, импорт."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import select

from app.api.deps import Access, child_access
from app.api.effects import after_change
from app.api.serial import care_dict, iso, sleep_dict
from app.core.parser import parse_message
from app.core.stats import build_days, weekly_stats
from app.core.texts import child_name, status_line, verb
from app.core.timeutil import fmt_dur, fmt_hm, local_date, local_dt, local_minutes, minutes_between, tz, utcnow
from app.models import CareEvent, DayRating, NightWaking, SleepSession
from app.services import sleep_service as svc
from app.services.subscription import days_left, is_premium_child

router = APIRouter(prefix="/api/children/{child_id}", tags=["sleep"])


def _sugg(s) -> dict | None:
    if s is None:
        return None
    return {"at": iso(s.at), "window_min": s.window_min, "type": s.window_type, "is_night": s.is_night,
            "based_on": s.based_on}


def _day_brief(d) -> dict | None:
    if d is None:
        return None
    return {
        "date": d.date.isoformat(), "total_min": d.total_sleep_min, "night_min": d.night_sleep_min,
        "day_min": d.day_sleep_min, "naps": d.naps_count, "awake_min": d.awake_min,
        "wakings": d.night_wakings, "longest_min": d.longest_stretch_min,
        "windows": [{"start": iso(w.start), "end": iso(w.end), "minutes": round(w.minutes), "type": w.type}
                    for w in d.windows],
    }


@router.get("/home")
async def home(acc: Access = Depends(child_access)) -> dict:
    s, child = acc.session, acc.child
    ctx = await svc.build_context(s, child)
    premium = await is_premium_child(s, child)
    st = ctx.state
    today = local_date(ctx.now, ctx.tz)
    days = ctx.days
    today_stats = next((d for d in reversed(days) if d.date == today), None)
    yesterday = next((d for d in reversed(days) if d.date == today - timedelta(days=1) and d.complete), None)

    awake = ctx.awake_today()
    expected = ctx.expected_awake()
    naps_today = st.naps_today
    sleep_today = sum(n.net_minutes(ctx.now) for n in naps_today)

    # лента дня: сны и уход с утреннего подъёма (или с полуночи)
    since = st.day_wake or local_dt(today, 0, ctx.tz)
    sleeps_rows = [x for x in await svc.load_sleeps(s, child.id, since - timedelta(hours=14))
                   if (x.start_at and x.start_at >= since - timedelta(hours=14)) or x.start_at is None]
    care_rows = (await s.execute(
        select(CareEvent).where(CareEvent.child_id == child.id, CareEvent.start_at >= since).order_by(CareEvent.start_at)
    )).scalars().all()

    ratings = (await s.execute(
        select(DayRating).where(DayRating.child_id == child.id, DayRating.user_id == acc.user.id,
                                DayRating.on_date >= today - timedelta(days=1))
    )).scalars().all()
    rated = {(r.on_date.isoformat(), r.part) for r in ratings}
    polls = []
    if st.day_wake is not None:
        night_date = (today - timedelta(days=1)).isoformat()
        if (night_date, "night") not in rated:
            polls.append({"part": "night", "date": night_date, "question": "Как прошла ночь?"})
    if local_minutes(ctx.now, ctx.tz) >= 18 * 60 and (today.isoformat(), "day") not in rated:
        polls.append({"part": "day", "date": today.isoformat(), "question": "Как прошёл день?"})

    tips = []
    if yesterday is not None:
        bn = next((w for w in yesterday.windows if w.type == "before_night"), None)
        if bn and bn.minutes > ctx.windows["before_night"] * 1.2:
            tips.append(f"Вчера окно перед ночью было {fmt_dur(bn.minutes)} — дольше обычного. "
                        "Сегодня попробуйте начать укладывать чуть раньше.")
        if yesterday.naps_count < ctx.norm.naps[0]:
            tips.append("Вчера было меньше дневных снов, чем обычно в этом возрасте — следите за усталостью к вечеру.")
        if (yesterday.longest_stretch_min or 0) >= 360:
            tips.append(f"Отличная ночь: самый длинный кусок — {fmt_dur(yesterday.longest_stretch_min)}.")
    if ctx.suggestion and st.status == "awake":
        tips.append(f"{'Ночной сон' if ctx.suggestion.is_night else 'Следующий сон'} ~в "
                    f"{fmt_hm(ctx.suggestion.at, ctx.tz)}.")

    weekly = None
    if premium and local_date(ctx.now, ctx.tz).weekday() in (0, 6):  # разбор режима — раз в неделю (вс/пн)
        ws = weekly_stats(ctx.sleeps, ctx.tz, ctx.now, ctx.norm, days_back=7)
        if ws["complete_days"] >= 4:
            weekly = {"week": today.isocalendar()[1], "conclusions": ws["conclusions"], "insights": ws["insights"][:3],
                      "cards": ws["cards"]}

    open_care = [c for c in care_rows if c.end_at is None and c.type in ("breast_left", "breast_right", "walk")]
    return {
        "child_id": child.id,
        "premium": premium,
        "days_left": await days_left(s, child.created_by_id),
        "status": {
            "state": st.status,
            "text": status_line(child.name, child.gender, st, ctx.suggestion, ctx.now, ctx.tz),
            "since": iso(st.since),
            "minutes": round(minutes_between(st.since, ctx.now)) if st.since else None,
            "sleep_id": st.current.id if st.current else None,
            "kind": st.current.kind if st.current else None,
        },
        "day": {"awake_min": round(awake), "expected_awake_min": expected,
                "remaining_min": max(0, round(expected - awake)), "sleep_today_min": round(sleep_today),
                "day_wake": iso(st.day_wake)},
        "suggestion": _sugg(ctx.suggestion),
        "windows": ctx.windows,
        "windows_based_on": "personal" if ctx.personal else "norm",
        "looking": ctx.looking,
        "special": ctx.special,
        "plan": ctx.plan() if premium else [],
        "timeline": {"sleeps": [sleep_dict(x) for x in sleeps_rows], "care": [care_dict(c) for c in care_rows]},
        "today": _day_brief(today_stats),
        "yesterday": _day_brief(yesterday),
        "show_yesterday": st.day_wake is not None and not [n for n in naps_today],
        "tips": tips,
        "polls": polls,
        "weekly_review": weekly,
        "past_banner": ctx.profile.tracking_days < 3 and len([d for d in days if d.complete]) < 2,
        "open_care": [care_dict(c) for c in open_care],
        "norm": {"wake_window": {k: list(v) for k, v in ctx.norm.wake_window.items()},
                 "total_sleep": list(ctx.norm.total_sleep), "naps": list(ctx.norm.naps)},
        "server_now": iso(ctx.now),
    }


class AtBody(BaseModel):
    at: datetime | None = None


def _at(body: AtBody | None) -> datetime:
    now = utcnow()
    if body is None or body.at is None:
        return now
    at = body.at if body.at.tzinfo else body.at.replace(tzinfo=tz("UTC"))
    if at > now + timedelta(minutes=1):
        raise HTTPException(400, "Время не может быть в будущем")
    return at


@router.post("/sleep/toggle")
async def toggle(body: AtBody | None = None, acc: Access = Depends(child_access)) -> dict:
    """Большая кнопка: спит → «Проснулся», не спит → «Уснул»."""
    s, child = acc.session, acc.child
    ctx = await svc.build_context(s, child)
    at = _at(body)
    g, nm = child.gender, child_name(child.name)
    if ctx.state.status in ("sleeping",):
        res = await svc.wake_up(s, ctx, acc.user.id, at)
        text = {"night_waking": f"{nm} {verb(g, 'woke')} ночью в {fmt_hm(at, ctx.tz)}",
                "night_end": f"{nm} {verb(g, 'woke')} в {fmt_hm(at, ctx.tz)} — доброе утро!",
                "woke": f"{nm} {verb(g, 'woke')} в {fmt_hm(at, ctx.tz)}"}.get(res.kind)
    elif ctx.state.status == "night_waking":
        res = await svc.fall_again(s, ctx, acc.user.id, at)
        text = f"{nm} {verb(g, 'fell_again')} в {fmt_hm(at, ctx.tz)}"
    else:
        res = await svc.fall_asleep(s, ctx, acc.user.id, at, source="app")
        text = f"{nm} {verb(g, 'fell')} в {fmt_hm(at, ctx.tz)}"
        if res.prev_awake_min:
            text += f" ({verb(g, 'was_awake')} {fmt_dur(res.prev_awake_min)})"
    if res.kind == "noop":
        raise HTTPException(409, res.message or "Нечего отмечать")
    await after_change(s, child, acc.user, text)
    return {"result": res.kind, "message": text, "offer_evening": res.offer_evening,
            "sleep": sleep_dict(res.sleep) if res.sleep else None}


@router.post("/sleep/settle")
async def settle(body: AtBody | None = None, acc: Access = Depends(child_access)) -> dict:
    ctx = await svc.build_context(acc.session, acc.child)
    res = await svc.start_settling(acc.session, ctx, acc.user.id, _at(body), source="app")
    if res.kind == "noop":
        raise HTTPException(409, res.message)
    await after_change(acc.session, acc.child, acc.user, f"начали укладывать в {fmt_hm(res.sleep.settle_start_at, ctx.tz)}")
    return {"sleep": sleep_dict(res.sleep)}


@router.post("/sleep/short-waking")
async def short_waking(acc: Access = Depends(child_access)) -> dict:
    ctx = await svc.build_context(acc.session, acc.child)
    res = await svc.short_waking(acc.session, ctx, acc.user.id, utcnow())
    if res.kind == "noop":
        raise HTTPException(409, res.message)
    await after_change(acc.session, acc.child, acc.user)
    return {"ok": True}


@router.post("/sleeps/{sleep_id}/morning")
async def morning(sleep_id: int, acc: Access = Depends(child_access)) -> dict:
    res = await svc.end_night_as_morning(acc.session, acc.child.id, sleep_id)
    await after_change(acc.session, acc.child, acc.user)
    return {"result": res.kind}


@router.post("/sleeps/{sleep_id}/evening")
async def evening(sleep_id: int, acc: Access = Depends(child_access)) -> dict:
    res = await svc.mark_evening(acc.session, acc.child.id, sleep_id)
    await after_change(acc.session, acc.child, acc.user)
    return {"result": res.kind}


@router.get("/sleeps")
async def list_sleeps(days: int = 7, acc: Access = Depends(child_access)) -> list[dict]:
    rows = await svc.load_sleeps(acc.session, acc.child.id, utcnow() - timedelta(days=min(days, 120)))
    return [sleep_dict(x) for x in rows]


class SleepIn(BaseModel):
    start: AwareDatetime
    end: AwareDatetime | None = None
    kind: str | None = None
    settle_start: AwareDatetime | None = None


class SleepPatch(BaseModel):
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    kind: str | None = None
    settle_start: AwareDatetime | None = None
    clear_end: bool = False


def _validate(start: datetime | None, end: datetime | None) -> None:
    now = utcnow() + timedelta(minutes=1)
    if start and start > now or end and end > now:
        raise HTTPException(400, "Время не может быть в будущем")
    if start and end and end <= start:
        raise HTTPException(400, "Пробуждение должно быть позже засыпания")
    if start and end and end - start > timedelta(hours=16):
        raise HTTPException(400, "Сон длиннее 16 часов — проверьте время")


@router.post("/sleeps")
async def create_sleep(body: SleepIn, acc: Access = Depends(child_access)) -> dict:
    _validate(body.start, body.end)
    if body.kind and body.kind not in ("day", "night", "evening"):
        raise HTTPException(400, "kind: day | night | evening")
    ctx = await svc.build_context(acc.session, acc.child)
    try:
        row = await svc.add_sleep(acc.session, ctx, acc.user.id, body.start, body.end, body.kind, source="app",
                                  settle_start=body.settle_start)
    except svc.SleepOverlap as e:
        raise HTTPException(409, e.message(ctx.tz)) from e
    await acc.session.refresh(row, ["wakings"])
    await after_change(acc.session, acc.child, acc.user)
    return sleep_dict(row)


@router.patch("/sleeps/{sleep_id}")
async def patch_sleep(sleep_id: int, body: SleepPatch, acc: Access = Depends(child_access)) -> dict:
    row = await acc.session.get(SleepSession, sleep_id)
    if row is None or row.child_id != acc.child.id:
        raise HTTPException(404, "Запись не найдена")
    start = body.start or row.start_at
    end = None if body.clear_end else (body.end or row.end_at)
    _validate(start, end)
    clash = await svc.find_overlap(acc.session, acc.child.id, start, end, exclude_id=row.id)
    if clash is not None:
        raise HTTPException(409, svc.SleepOverlap(clash).message(acc.child.timezone))
    row.start_at, row.end_at = start, end
    if body.kind:
        row.kind = body.kind
    if body.settle_start:
        row.settle_start_at = body.settle_start
    await acc.session.flush()
    await after_change(acc.session, acc.child, acc.user)
    return sleep_dict(row)


@router.delete("/sleeps/{sleep_id}")
async def delete_sleep(sleep_id: int, acc: Access = Depends(child_access)) -> dict:
    ok = await svc.delete_sleep(acc.session, acc.child.id, sleep_id)
    if not ok:
        raise HTTPException(404, "Запись не найдена")
    await after_change(acc.session, acc.child, acc.user)
    return {"ok": True}


class WakingIn(BaseModel):
    start: AwareDatetime
    end: AwareDatetime | None = None
    short: bool = False


@router.post("/sleeps/{sleep_id}/wakings")
async def add_waking(sleep_id: int, body: WakingIn, acc: Access = Depends(child_access)) -> dict:
    row = await acc.session.get(SleepSession, sleep_id)
    if row is None or row.child_id != acc.child.id:
        raise HTTPException(404, "Запись не найдена")
    acc.session.add(NightWaking(sleep_id=sleep_id, start_at=body.start, end_at=body.end, short=body.short))
    await acc.session.flush()
    await acc.session.refresh(row, ["wakings"])
    return sleep_dict(row)


@router.delete("/wakings/{waking_id}")
async def delete_waking(waking_id: int, acc: Access = Depends(child_access)) -> dict:
    msg = await svc.undo(acc.session, acc.child.id, "waking", waking_id)
    return {"message": msg}


class BulkIn(BaseModel):
    text: str


@router.post("/sleeps/bulk")
async def bulk(body: BulkIn, acc: Access = Depends(child_access)) -> dict:
    """«Дописать сны»: строки текста → тот же парсер, что и в боте."""
    ctx = await svc.build_context(acc.session, acc.child)
    events = parse_message(body.text, utcnow(), ctx.tz)
    from app.bot.handlers.text_input import apply_event

    applied, ambiguous = [], []
    for ev in sorted(events, key=lambda e: (e.at or e.start or utcnow())):
        if ev.ambiguous:
            ambiguous.append(ev.raw)
            continue
        ctx = await svc.build_context(acc.session, acc.child)
        text, _t, _i = await apply_event(acc.session, ctx, acc.user.id, ev)
        (ambiguous if text.startswith("⚠️") else applied).append(text)
    await after_change(acc.session, acc.child, acc.user)
    return {"applied": applied, "ambiguous": ambiguous, "recognized": len(events)}


@router.post("/sleeps/import")
async def import_csv(file: UploadFile, acc: Access = Depends(child_access)) -> dict:
    """CSV: start,end[,kind] — локальное время ребёнка «ГГГГ-ММ-ДД ЧЧ:ММ» (или ДД.ММ.ГГГГ ЧЧ:ММ)."""
    raw = (await file.read()).decode("utf-8-sig", errors="replace")
    sample = raw[:2048]
    dialect = csv.Sniffer().sniff(sample, delimiters=",;\t") if sample.strip() else csv.excel
    reader = csv.reader(io.StringIO(raw), dialect)
    ctx = await svc.build_context(acc.session, acc.child)
    zone = tz(ctx.tz)
    added, errors = 0, []

    def parse(v: str) -> datetime | None:
        v = v.strip()
        for fmt in ("%Y-%m-%d %H:%M", "%d.%m.%Y %H:%M", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                return datetime.strptime(v, fmt).replace(tzinfo=zone)
            except ValueError:
                continue
        return None

    for i, row in enumerate(reader, start=1):
        if not row or row[0].strip().lower() in ("start", "начало", "уснул"):
            continue
        start = parse(row[0])
        end = parse(row[1]) if len(row) > 1 and row[1].strip() else None
        kind = row[2].strip().lower() if len(row) > 2 and row[2].strip() else None
        kind = {"ночь": "night", "день": "day", "night": "night", "day": "day", "evening": "evening"}.get(kind or "", None)
        if start is None or (end is not None and end <= start):
            errors.append(f"Строка {i}: не удалось разобрать время")
            continue
        try:
            await svc.add_sleep(acc.session, ctx, acc.user.id, start, end, kind, source="import")
        except svc.SleepOverlap:
            errors.append(f"Строка {i}: пересекается с уже записанным сном — пропущена")
            continue
        added += 1
        if added > 5000:
            break
    await after_change(acc.session, acc.child, acc.user)
    return {"added": added, "errors": errors[:20]}


class RatingIn(BaseModel):
    date: str
    part: str
    rating: str


@router.post("/ratings")
async def rate(body: RatingIn, acc: Access = Depends(child_access)) -> dict:
    from datetime import date as _date

    from sqlalchemy.dialects.postgresql import insert as pg_insert

    if body.part not in ("day", "night") or body.rating not in ("calm", "medium", "hard"):
        raise HTTPException(400, "Неверное значение")
    stmt = pg_insert(DayRating).values(child_id=acc.child.id, user_id=acc.user.id, on_date=_date.fromisoformat(body.date),
                                       part=body.part, rating=body.rating)
    await acc.session.execute(stmt.on_conflict_do_update(constraint="uq_day_rating", set_={"rating": body.rating}))
    return {"ok": True}


@router.get("/days")
async def days_detail(days: int = 7, acc: Access = Depends(child_access)) -> list[dict]:
    """Детализация по дням (сутки малыша)."""
    ctx = await svc.build_context(acc.session, acc.child, days_back=days + 2)
    out = [_day_brief(d) for d in build_days(ctx.sleeps, ctx.tz, ctx.now)]
    return out[-days:]
