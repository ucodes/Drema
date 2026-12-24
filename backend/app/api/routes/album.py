"""Вкладка «Альбом»: заметки о малыше и ежемесячная «страница журнала»."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select

from app.api.deps import Access, child_access
from app.api.serial import growth_dict, note_dict, special_dict
from app.core.norms import format_age
from app.core.stats import build_days
from app.core.timeutil import fmt_dur, local_dt
from app.models import CareEvent, GrowthRecord, Note, SpecialDay, Tooth
from app.services.sleep_service import load_sleeps, to_domain

router = APIRouter(prefix="/api/children/{child_id}", tags=["album"])


@router.get("/notes")
async def notes(acc: Access = Depends(child_access)) -> list[dict]:
    rows = (await acc.session.execute(select(Note).where(Note.child_id == acc.child.id)
                                      .order_by(Note.on_date.desc(), Note.id.desc()).limit(300))).scalars().all()
    return [note_dict(n) for n in rows]


class NoteIn(BaseModel):
    date: date
    text: str
    kind: str = "note"


@router.post("/notes")
async def add_note(body: NoteIn, acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Пустая заметка")
    n = Note(child_id=acc.child.id, author_id=acc.user.id, on_date=body.date, text=text[:2000],
             kind=body.kind if body.kind in ("note", "milestone") else "note")
    acc.session.add(n)
    await acc.session.flush()
    return note_dict(n)


@router.delete("/notes/{note_id}")
async def delete_note(note_id: int, acc: Access = Depends(child_access)) -> dict:
    await acc.session.execute(delete(Note).where(Note.id == note_id, Note.child_id == acc.child.id))
    return {"ok": True}


def _month_bounds(month: str) -> tuple[date, date]:
    y, m = (int(x) for x in month.split("-"))
    first = date(y, m, 1)
    nxt = date(y + (m == 12), 1 if m == 12 else m + 1, 1)
    return first, nxt


@router.get("/journal")
async def journal(month: str, acc: Access = Depends(child_access)) -> dict:
    """Страница журнала за месяц: возраст, сон, заметки, вехи, рост, зубки, особые дни."""
    try:
        first, nxt = _month_bounds(month)
    except ValueError as e:
        raise HTTPException(400, "month=ГГГГ-ММ") from e
    c, s = acc.child, acc.session
    tzname = c.timezone
    a, b = local_dt(first, 0, tzname), local_dt(nxt, 0, tzname)
    sleeps = [to_domain(x) for x in await load_sleeps(s, c.id, a - timedelta(days=1)) if x.start_at and x.start_at < b]
    days = [d for d in build_days(sleeps, tzname, b) if first <= d.date < nxt and d.complete]
    avg = (lambda xs: sum(xs) / len(xs) if xs else None)
    longest_night = max((d.longest_stretch_min or 0 for d in days), default=None)
    notes_rows = (await s.execute(select(Note).where(Note.child_id == c.id, Note.on_date >= first, Note.on_date < nxt)
                                  .order_by(Note.on_date))).scalars().all()
    growth_rows = (await s.execute(select(GrowthRecord).where(GrowthRecord.child_id == c.id,
                                                              GrowthRecord.measured_on >= first,
                                                              GrowthRecord.measured_on < nxt))).scalars().all()
    teeth_rows = (await s.execute(select(Tooth).where(Tooth.child_id == c.id, Tooth.erupted_on >= first,
                                                      Tooth.erupted_on < nxt))).scalars().all()
    special_rows = (await s.execute(select(SpecialDay).where(SpecialDay.child_id == c.id, SpecialDay.on_date >= first,
                                                             SpecialDay.on_date < nxt))).scalars().all()
    walks = (await s.execute(select(CareEvent).where(CareEvent.child_id == c.id, CareEvent.type == "walk",
                                                     CareEvent.start_at >= a, CareEvent.start_at < b))).scalars().all()
    walk_min = sum(int(((w.end_at or w.start_at) - w.start_at).total_seconds() // 60) for w in walks)
    return {
        "month": month,
        "age_at_end": format_age(c.birth_date, nxt - timedelta(days=1)),
        "sleep": {
            "days": len(days),
            "avg_total": fmt_dur(avg([d.total_sleep_min for d in days])) if days else None,
            "avg_night": fmt_dur(avg([d.night_sleep_min for d in days])) if days else None,
            "avg_naps": round(avg([d.naps_count for d in days]), 1) if days else None,
            "longest_night": fmt_dur(longest_night) if longest_night else None,
        },
        "walk_hours": round(walk_min / 60, 1),
        "notes": [note_dict(n) for n in notes_rows],
        "growth": [growth_dict(g) for g in growth_rows],
        "teeth": [{"code": t.code, "date": t.erupted_on.isoformat()} for t in teeth_rows],
        "special": [special_dict(x) for x in special_rows],
    }
