"""Вкладка «Альбом»: фото по месяцам, заметки о малыше и ежемесячная «страница журнала»."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.api.deps import Access, child_access
from app.api.serial import growth_dict, note_dict, special_dict
from app.core.norms import format_age
from app.core.stats import build_days
from app.core.timeutil import fmt_dur, local_dt
from app.models import AlbumPhoto, CareEvent, GrowthRecord, Note, SpecialDay, Tooth
from app.services.photos import album_file, remove_album_photo, save_album_photo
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


LAST_MONTH = 36
# Приложение сжимает снимки до 1600 px ещё в телефоне; пределы — с запасом на случай детальных фото
MAX_PHOTO, MAX_SMALL = 3 * 1024 * 1024, 300 * 1024


async def _album_row(acc: Access, month: int) -> AlbumPhoto | None:
    return (await acc.session.execute(select(AlbumPhoto).where(AlbumPhoto.child_id == acc.child.id,
                                                               AlbumPhoto.month == month))).scalar_one_or_none()


async def _read_jpeg(file: UploadFile, limit: int) -> bytes:
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(400, "Фото слишком большое")
    if not data.startswith(b"\xff\xd8\xff"):
        raise HTTPException(400, "Нужна фотография в формате JPEG")
    return data


@router.get("/album")
async def album(acc: Access = Depends(child_access)) -> list[dict]:
    rows = (await acc.session.execute(select(AlbumPhoto).where(AlbumPhoto.child_id == acc.child.id)
                                      .order_by(AlbumPhoto.month))).scalars().all()
    return [{"month": r.month, "v": r.file} for r in rows]


@router.get("/album/{month}")
async def album_photo(month: int, small: bool = False, acc: Access = Depends(child_access)):
    """Фото видно только участникам дневника. Имя файла меняется при замене, поэтому кэшируем надолго."""
    row = await _album_row(acc, month)
    path = album_file(acc.child.id, row.file, small) if row else None
    if path is None or not path.exists():
        raise HTTPException(404, "Фото нет")
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=2592000", "X-Content-Type-Options": "nosniff"})


@router.put("/album/{month}")
async def put_album_photo(month: int, photo: UploadFile, small: UploadFile,
                          acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    if not 0 <= month <= LAST_MONTH:
        raise HTTPException(400, "Альбом — от рождения до трёх лет")
    big, little = await _read_jpeg(photo, MAX_PHOTO), await _read_jpeg(small, MAX_SMALL)
    child_id = acc.child.id
    old = await _album_row(acc, month)
    old_file = old.file if old else None
    name = save_album_photo(child_id, big, little)
    try:
        values = {"file": name, "author_id": acc.user.id}
        await acc.session.execute(pg_insert(AlbumPhoto).values(child_id=child_id, month=month, **values)
                                  .on_conflict_do_update(constraint="uq_album_month", set_=values))
        # Старый файл вернуть нельзя: убираем его только после записи нового в базу
        await acc.session.commit()
    except Exception:
        remove_album_photo(child_id, name)
        raise
    if old_file:
        remove_album_photo(child_id, old_file)
    return {"month": month, "v": name}


@router.delete("/album/{month}")
async def delete_album_photo(month: int, acc: Access = Depends(child_access)) -> dict:
    row = await _album_row(acc, month)
    if row:
        name = row.file
        await acc.session.delete(row)
        await acc.session.commit()
        remove_album_photo(acc.child.id, name)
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
