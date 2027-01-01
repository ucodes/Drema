"""Вкладка «Уход»: кормления, подгузники, прогулка, купание."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select

from app.api.deps import Access, child_access
from app.api.effects import after_change
from app.api.serial import care_dict
from app.core.feeding import breast_parts, count_feeds
from app.core.timeutil import fmt_hm, local_date, local_dt, utcnow
from app.models import CARE_TYPES, CareEvent

router = APIRouter(prefix="/api/children/{child_id}/care", tags=["care"])

LABELS = {"breast_left": "покормили (левая грудь)", "breast_right": "покормили (правая грудь)",
          "bottle": "бутылочка", "solid": "прикорм", "diaper_wet": "мокрый подгузник",
          "diaper_dirty": "грязный подгузник", "diaper_mixed": "подгузник", "walk": "прогулка", "bath": "купание",
          "pump": "сцеживание"}
TIMER_TYPES = ("breast_left", "breast_right", "walk", "pump")


@router.get("")
async def list_care(days: int = 1, acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    tzname = acc.child.timezone
    today = local_date(utcnow(), tzname)
    start = local_dt(today - timedelta(days=max(1, min(days, 30)) - 1), 0, tzname)
    rows = (await acc.session.execute(select(CareEvent).where(CareEvent.child_id == acc.child.id,
                                                              CareEvent.start_at >= start)
                                      .order_by(CareEvent.start_at.desc()))).scalars().all()
    today_start = local_dt(today, 0, tzname)
    today_rows = [r for r in rows if r.start_at >= today_start]
    cnt = Counter(r.type for r in today_rows)
    last_feed = next((r for r in rows if r.type in ("breast_left", "breast_right", "bottle")), None)
    last_breast = next((r for r in rows if r.type in ("breast_left", "breast_right")), None)
    return {
        "events": [care_dict(r) for r in rows],
        "summary": {
            "feeds": count_feeds(today_rows),
            "bottle_ml": sum(r.amount_ml or 0 for r in today_rows if r.type == "bottle"),
            "solids": cnt["solid"],
            "diapers_wet": cnt["diaper_wet"] + cnt["diaper_mixed"],
            "diapers_dirty": cnt["diaper_dirty"] + cnt["diaper_mixed"],
            "walk_min": sum(int(((r.end_at or utcnow()) - r.start_at).total_seconds() // 60)
                            for r in today_rows if r.type == "walk"),
            "baths": cnt["bath"],
            "last_feed_at": last_feed.start_at.isoformat() if last_feed else None,
            "next_breast": ("breast_right" if last_breast and last_breast.type == "breast_left" else "breast_left"),
        },
    }


class CareIn(BaseModel):
    type: str
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    amount_ml: int | None = None
    note: str | None = None
    data: dict | None = None
    timer: bool = False


@router.post("")
async def add_care(body: CareIn, acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    if body.type not in CARE_TYPES:
        raise HTTPException(400, "Неизвестный тип записи")
    now = utcnow()
    start = body.start or now
    if start > now + timedelta(minutes=1):
        raise HTTPException(400, "Время не может быть в будущем")
    if body.timer and body.type in TIMER_TYPES:
        # закрываем другой открытый таймер кормления
        opened = (await acc.session.execute(select(CareEvent).where(
            CareEvent.child_id == acc.child.id, CareEvent.end_at.is_(None),
            CareEvent.type.in_(("breast_left", "breast_right"))))).scalars().all()
        for o in opened:
            o.end_at = now
        end = None
    else:
        end = body.end
    row = CareEvent(child_id=acc.child.id, type=body.type, start_at=start, end_at=end, amount_ml=body.amount_ml,
                    note=body.note, data=body.data or {}, created_by_id=acc.user.id)
    acc.session.add(row)
    await acc.session.flush()
    text = LABELS.get(body.type, body.type)
    if body.type == "bottle" and body.amount_ml:
        text += f" {body.amount_ml} мл"
    await after_change(acc.session, acc.child, acc.user, f"{text} в {fmt_hm(start, acc.child.timezone)}")
    return care_dict(row)


class PastFeedingIn(BaseModel):
    kind: Literal["breast", "bottle", "pump"]
    start: AwareDatetime
    left_min: int = Field(0, ge=0, le=120)
    right_min: int = Field(0, ge=0, le=120)
    last: Literal["left", "right"] | None = None  # какой грудью закончили
    amount_ml: int | None = Field(None, ge=1, le=1000)


@router.post("/past-feeding")
async def add_past_feeding(body: PastFeedingIn, acc: Access = Depends(child_access)) -> list[dict]:
    """Кормление, которое забыли отметить вовремя."""
    await acc.require_premium()
    now, tzname = utcnow(), acc.child.timezone
    if body.start > now:
        raise HTTPException(400, "Это время ещё не наступило")
    data: dict = {}
    if body.kind == "breast":
        parts = breast_parts(body.start, body.left_min, body.right_min, body.last)
        if not parts:
            raise HTTPException(400, "Укажите, сколько минут кормили")
        if parts[-1][2] > now + timedelta(minutes=1):
            raise HTTPException(400, "Получается, что кормление ещё идёт. Проверьте время начала и минуты")
        if len(parts) == 2:
            data = {"feed": uuid4().hex}
        sides = {"breast_left": f"левая {body.left_min} мин", "breast_right": f"правая {body.right_min} мин"}
        text = f"покормили ({', '.join(sides[p[0]] for p in parts)})"
    else:
        parts = [(body.kind, body.start, None)]
        text = LABELS[body.kind] + (f" {body.amount_ml} мл" if body.amount_ml else "")
    rows = [CareEvent(child_id=acc.child.id, type=kind, start_at=start, end_at=end, data=data, created_by_id=acc.user.id,
                      amount_ml=None if body.kind == "breast" else body.amount_ml) for kind, start, end in parts]
    acc.session.add_all(rows)
    await acc.session.flush()
    days_ago = (local_date(now, tzname) - local_date(body.start, tzname)).days
    day = {0: "", 1: "вчера "}.get(days_ago, f"{local_date(body.start, tzname):%d.%m} ")
    await after_change(acc.session, acc.child, acc.user, f"{text} {day}в {fmt_hm(body.start, tzname)}")
    return [care_dict(r) for r in rows]


@router.post("/{event_id}/stop")
async def stop_timer(event_id: int, acc: Access = Depends(child_access)) -> dict:
    row = await acc.session.get(CareEvent, event_id)
    if row is None or row.child_id != acc.child.id:
        raise HTTPException(404, "Запись не найдена")
    row.end_at = utcnow()
    return care_dict(row)


class CarePatch(BaseModel):
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    amount_ml: int | None = None
    note: str | None = None


@router.patch("/{event_id}")
async def patch_care(event_id: int, body: CarePatch, acc: Access = Depends(child_access)) -> dict:
    row = await acc.session.get(CareEvent, event_id)
    if row is None or row.child_id != acc.child.id:
        raise HTTPException(404, "Запись не найдена")
    for f, col in (("start", "start_at"), ("end", "end_at"), ("amount_ml", "amount_ml"), ("note", "note")):
        v = getattr(body, f)
        if v is not None:
            setattr(row, col, v)
    return care_dict(row)


@router.delete("/{event_id}")
async def delete_care(event_id: int, acc: Access = Depends(child_access)) -> dict:
    row = await acc.session.get(CareEvent, event_id)
    if row is None or row.child_id != acc.child.id:
        raise HTTPException(404, "Запись не найдена")
    await acc.session.delete(row)
    return {"ok": True}
