"""Вкладка «Развитие»: зубки, рост и вес, скачки."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.api.deps import Access, child_access
from app.api.serial import growth_dict
from app.core.norms import leap_status, leaps
from app.core.timeutil import local_date, utcnow
from app.models import GrowthRecord, Tooth

router = APIRouter(prefix="/api/children/{child_id}", tags=["development"])

# Схема зубов: U/L — верх/низ, R/L — право/лево, 1–5 — от центра. Типичный возраст прорезывания (мес).
TEETH = {
    "1": ("Центральный резец", (6, 10), (8, 12)),
    "2": ("Боковой резец", (9, 13), (10, 16)),
    "3": ("Клык", (16, 22), (17, 23)),
    "4": ("Первый моляр", (13, 19), (14, 18)),
    "5": ("Второй моляр", (23, 31), (25, 33)),
}


@router.get("/teeth")
async def teeth(acc: Access = Depends(child_access)) -> dict:
    rows = (await acc.session.execute(select(Tooth).where(Tooth.child_id == acc.child.id))).scalars().all()
    have = {r.code: r.erupted_on.isoformat() if r.erupted_on else None for r in rows}
    scheme = []
    for jaw in ("U", "L"):
        for side in ("R", "L"):
            for n, (title, upper, lower) in TEETH.items():
                code = f"{jaw}{side}{n}"
                rng = upper if jaw == "U" else lower
                scheme.append({"code": code, "jaw": jaw, "side": side, "n": int(n), "title": title,
                               "typical_months": list(rng), "erupted_on": have.get(code)})
    return {"teeth": scheme, "count": sum(1 for v in have.values() if v)}


class ToothIn(BaseModel):
    erupted_on: date | None = None


@router.put("/teeth/{code}")
async def set_tooth(code: str, body: ToothIn, acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    if len(code) != 3 or code[0] not in "UL" or code[1] not in "RL" or code[2] not in TEETH:
        raise HTTPException(400, "Неверный код зуба")
    if body.erupted_on and body.erupted_on > local_date(utcnow(), acc.child.timezone):
        raise HTTPException(400, "Дата ещё не наступила")
    if body.erupted_on and acc.child.birth_date and body.erupted_on < acc.child.birth_date:
        raise HTTPException(400, "Дата раньше дня рождения")
    if body.erupted_on is None:
        await acc.session.execute(delete(Tooth).where(Tooth.child_id == acc.child.id, Tooth.code == code))
    else:
        await acc.session.execute(pg_insert(Tooth).values(child_id=acc.child.id, code=code, erupted_on=body.erupted_on)
                                  .on_conflict_do_update(constraint="uq_tooth", set_={"erupted_on": body.erupted_on}))
    return {"ok": True}


@router.get("/growth")
async def growth(acc: Access = Depends(child_access)) -> list[dict]:
    rows = (await acc.session.execute(select(GrowthRecord).where(GrowthRecord.child_id == acc.child.id)
                                      .order_by(GrowthRecord.measured_on))).scalars().all()
    return [growth_dict(r) for r in rows]


class GrowthIn(BaseModel):
    date: date
    height_cm: float | None = None
    weight_kg: float | None = None
    head_cm: float | None = None


@router.post("/growth")
async def add_growth(body: GrowthIn, acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    if body.height_cm is None and body.weight_kg is None and body.head_cm is None:
        raise HTTPException(400, "Укажите рост, вес или окружность головы")
    if body.weight_kg and not 0.5 <= body.weight_kg <= 40:
        raise HTTPException(400, "Вес выглядит странно — проверьте")
    if body.height_cm and not 25 <= body.height_cm <= 140:
        raise HTTPException(400, "Рост выглядит странно — проверьте")
    row = GrowthRecord(child_id=acc.child.id, measured_on=body.date, height_cm=body.height_cm,
                       weight_kg=body.weight_kg, head_cm=body.head_cm)
    acc.session.add(row)
    await acc.session.flush()
    return growth_dict(row)


@router.delete("/growth/{record_id}")
async def delete_growth(record_id: int, acc: Access = Depends(child_access)) -> dict:
    await acc.session.execute(delete(GrowthRecord).where(GrowthRecord.id == record_id,
                                                         GrowthRecord.child_id == acc.child.id))
    return {"ok": True}


@router.get("/leaps")
async def child_leaps(acc: Access = Depends(child_access)) -> dict:
    c = acc.child
    today = local_date(utcnow(), c.timezone)
    status = leap_status(c.birth_date, c.due_date, today)
    anchor = c.due_date or c.birth_date
    items = []
    for lp in leaps():
        start = anchor + timedelta(weeks=lp["week"] - 1) if anchor else None
        items.append({**lp, "start": start.isoformat() if start else None,
                      "end": (start + timedelta(weeks=3)).isoformat() if start else None})
    return {**status, "leaps": items}
