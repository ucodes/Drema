"""Профиль пользователя, дети, настройки уведомлений, подписка."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import current_user
from app.api.deps import Access, child_access
from app.api.serial import child_dict, iso
from app.config import settings
from app.core.geo import find_timezone
from app.db import get_session
from app.models import User
from app.services.accounts import create_child, get_active_child, get_membership, notify_settings, user_children
from app.services.family import referral_link
from app.services.subscription import active_until, current_plan, days_left, ensure_trial, is_unlimited, plans

router = APIRouter(prefix="/api", tags=["me"])


@router.get("/health")
async def health() -> dict:
    return {"ok": True}


@router.get("/config")
async def config() -> dict:
    return {"bot_username": settings.bot_username, "plans": plans(), "trial_days": settings.trial_days,
            "referral_bonus_days": settings.referral_bonus_days}


@router.get("/me")
async def me(user: User = Depends(current_user), session: AsyncSession = Depends(get_session, scope="function")) -> dict:
    kids = await user_children(session, user.id)
    active = await get_active_child(session, user)
    unlimited = is_unlimited(user.id)
    plan = await current_plan(session, user.id)
    until = None if unlimited else await active_until(session, user.id)
    return {
        "id": user.id, "first_name": user.first_name, "theme": user.theme, "prefs": user.prefs or {},
        "quiet_hours": user.quiet_hours, "notify_all_off": user.notify_all_off,
        "onboarding_done": user.onboarding_done,
        "children": [child_dict(c, m.role) for c, m in kids],
        "active_child_id": active.id if active else None,
        "subscription": {"plan": plan.plan if plan else None, "until": iso(until),
                         "days_left": await days_left(session, user.id), "active": unlimited or bool(plan),
                         "unlimited": unlimited},
        "is_admin": user.id in settings.admins,
        "referral_link": referral_link(user.referral_code),
        "bot_link": f"https://t.me/{settings.bot_username}",
    }


class ActiveChildIn(BaseModel):
    child_id: int


@router.post("/me/active-child")
async def set_active(body: ActiveChildIn, user: User = Depends(current_user),
                     session: AsyncSession = Depends(get_session, scope="function")) -> dict:
    if await get_membership(session, body.child_id, user.id) is None:
        raise HTTPException(404, "Дневник не найден")
    user.active_child_id = body.child_id
    try:
        from app.services.notify import update_pin

        await update_pin(session, user, force=True)
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True}


class MePatch(BaseModel):
    theme: str | None = None
    prefs: dict | None = None
    quiet_hours: str | None = None
    notify_all_off: bool | None = None


@router.patch("/me")
async def patch_me(body: MePatch, user: User = Depends(current_user)) -> dict:
    if body.theme in ("light", "dark", "auto"):
        user.theme = body.theme
    if body.prefs is not None:
        user.prefs = {**(user.prefs or {}), **body.prefs}
    if body.quiet_hours in ("22-7", "23-6", "21-8", "off"):
        user.quiet_hours = body.quiet_hours
    if body.notify_all_off is not None:
        user.notify_all_off = body.notify_all_off
    return {"ok": True}


class ChildIn(BaseModel):
    name: str | None = None
    gender: str | None = None
    birth_date: date | None = None
    due_date: date | None = None
    city: str | None = None
    timezone: str | None = None


@router.post("/children")
async def add_child(body: ChildIn, user: User = Depends(current_user),
                    session: AsyncSession = Depends(get_session, scope="function")) -> dict:
    zone = body.timezone or (find_timezone(body.city) if body.city else None) or "Europe/Moscow"
    child = await create_child(session, user, name=(body.name or None), gender=body.gender, birth_date=body.birth_date,
                               timezone=zone, city=body.city, due_date=body.due_date)
    if not user.onboarding_done:
        user.onboarding_done = True
        await ensure_trial(session, user)
    return child_dict(child, "creator")


@router.get("/children/{child_id}/notify")
async def get_notify(acc: Access = Depends(child_access)) -> dict:
    return {"notify": notify_settings(acc.membership), "quiet_hours": acc.user.quiet_hours,
            "all_off": acc.user.notify_all_off}


@router.put("/children/{child_id}/notify")
async def put_notify(body: dict, acc: Access = Depends(child_access)) -> dict:
    data = notify_settings(acc.membership)
    for k, v in body.items():
        if k in data:
            data[k] = int(v) if k == "put_down_lead" else bool(v)
    acc.membership.notify = data
    return {"notify": data}


class InvoiceIn(BaseModel):
    plan: str


@router.post("/subscription/invoice")
async def invoice(body: InvoiceIn, user: User = Depends(current_user)) -> dict:
    if body.plan not in plans():
        raise HTTPException(400, "Неизвестный тариф")
    from app.bot.handlers.payments import create_invoice_link

    try:
        link = await create_invoice_link(user.id, body.plan)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, "Не удалось создать счёт. Попробуйте оплатить в чате с ботом.") from e
    return {"link": link}
