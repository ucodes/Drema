"""Семья в Mini App."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import Access, child_access
from app.services.accounts import child_members
from app.services.family import create_invite, leave, remove_member

router = APIRouter(prefix="/api/children/{child_id}/family", tags=["family"])


@router.get("")
async def members(acc: Access = Depends(child_access)) -> dict:
    rows = await child_members(acc.session, acc.child.id)
    return {
        "me": acc.user.id, "is_creator": acc.is_creator,
        "members": [{"id": u.id, "name": u.first_name or "Без имени", "role": m.role,
                     "joined_at": m.joined_at.isoformat()} for u, m in rows],
    }


@router.post("/invite")
async def invite(acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    return {"link": await create_invite(acc.session, acc.child, acc.user)}


@router.delete("/{user_id}")
async def remove(user_id: int, acc: Access = Depends(child_access)) -> dict:
    msg = await remove_member(acc.session, acc.child.id, acc.user.id, user_id)
    if msg != "Участник удалён.":
        raise HTTPException(400, msg)
    return {"message": msg}


@router.post("/leave")
async def leave_diary(acc: Access = Depends(child_access)) -> dict:
    return {"message": await leave(acc.session, acc.child.id, acc.user)}
