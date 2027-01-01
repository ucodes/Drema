"""О малыше, фото, режим дня, особые дни."""
from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.api.deps import Access, child_access
from app.api.serial import child_dict, special_dict
from app.config import settings
from app.core.geo import find_timezone
from app.core.timeutil import tz
from app.models import SPECIAL_KINDS, SpecialDay
from app.services.family import delete_diary
from app.services.notify import after_diary_deleted

router = APIRouter(prefix="/api/children/{child_id}", tags=["children"])


@router.get("")
async def get_child(acc: Access = Depends(child_access)) -> dict:
    return child_dict(acc.child, acc.membership.role)


class ChildPatch(BaseModel):
    name: str | None = None
    gender: str | None = None
    birth_date: date | None = None
    due_date: date | None = None
    clear_due_date: bool = False
    city: str | None = None
    timezone: str | None = None
    bedtime_from: int | None = None
    bedtime_to: int | None = None
    wake_from: int | None = None
    wake_to: int | None = None
    regime: dict | None = None


@router.patch("")
async def patch_child(body: ChildPatch, acc: Access = Depends(child_access)) -> dict:
    c = acc.child
    if body.name is not None:
        c.name = body.name.strip()[:64] or None
    if body.gender in ("m", "f"):
        c.gender = body.gender
    if body.birth_date:
        if body.birth_date > date.today():
            raise HTTPException(400, "Дата рождения не может быть в будущем")
        c.birth_date = body.birth_date
    if body.clear_due_date:
        c.due_date = None
    elif body.due_date:
        c.due_date = body.due_date
    if body.city:
        c.city = body.city
        zone = find_timezone(body.city)
        if zone:
            c.timezone = zone
    if body.timezone:
        tz(body.timezone)
        c.timezone = body.timezone
    for f in ("bedtime_from", "bedtime_to", "wake_from", "wake_to"):
        v = getattr(body, f)
        if v is not None:
            setattr(c, f, int(v) % 1440)
    if body.regime is not None:
        allowed = {k: body.regime[k] for k in ("desired_wake", "desired_bedtime", "naps", "strict") if k in body.regime}
        c.regime = allowed
    return child_dict(c, acc.membership.role)


@router.delete("")
async def remove_child(acc: Access = Depends(child_access)) -> dict:
    """Удалить дневник со всеми записями. Подписка не нужна: свои данные можно удалить всегда."""
    name = acc.child.name
    members = await delete_diary(acc.session, acc.child.id, acc.user)
    if members is None:
        raise HTTPException(403, "Удалить дневник может только его создатель")
    await after_diary_deleted(acc.session, name, acc.user, members)
    return {"message": "Дневник удалён"}


@router.post("/photo")
async def upload_photo(file: UploadFile, acc: Access = Depends(child_access)) -> dict:
    if not acc.is_creator:
        raise HTTPException(403, "Менять фото может только создатель дневника")
    if file.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(400, "Нужна картинка JPG, PNG или WEBP")
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(400, "Фото больше 5 МБ")
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[file.content_type]
    name = f"child_{acc.child.id}_{uuid.uuid4().hex[:8]}.{ext}"
    (settings.media_dir / name).write_bytes(data)
    if acc.child.photo_path:
        old = settings.media_dir / acc.child.photo_path
        if old.exists():
            old.unlink(missing_ok=True)
    acc.child.photo_path = name
    return {"ok": True}


@router.get("/photo")
async def get_photo(acc: Access = Depends(child_access)):
    """Фото видно только участникам дневника (проверка доступа в child_access)."""
    if not acc.child.photo_path:
        raise HTTPException(404, "Фото нет")
    path = settings.media_dir / acc.child.photo_path
    if not path.exists():
        raise HTTPException(404, "Фото нет")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/special-days")
async def list_special(acc: Access = Depends(child_access)) -> list[dict]:
    rows = (await acc.session.execute(select(SpecialDay).where(SpecialDay.child_id == acc.child.id)
                                      .order_by(SpecialDay.on_date.desc()).limit(100))).scalars().all()
    return [special_dict(r) for r in rows]


class SpecialIn(BaseModel):
    date: date
    kind: str
    note: str | None = None


@router.post("/special-days")
async def add_special(body: SpecialIn, acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    if body.kind not in SPECIAL_KINDS:
        raise HTTPException(400, "Неизвестный тип дня")
    await acc.session.execute(pg_insert(SpecialDay).values(child_id=acc.child.id, on_date=body.date, kind=body.kind,
                                                           note=body.note)
                              .on_conflict_do_update(constraint="uq_special_day", set_={"note": body.note}))
    return {"ok": True}


@router.delete("/special-days/{special_id}")
async def delete_special(special_id: int, acc: Access = Depends(child_access)) -> dict:
    await acc.session.execute(delete(SpecialDay).where(SpecialDay.id == special_id, SpecialDay.child_id == acc.child.id))
    return {"ok": True}
