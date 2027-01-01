"""Страница администратора: статистика сервиса. Доступ — только ADMIN_IDS."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import current_user
from app.config import settings
from app.db import get_session
from app.models import User
from app.services import admin as svc


async def admin_user(user: User = Depends(current_user)) -> User:
    if user.id not in settings.admins:
        raise HTTPException(status_code=403, detail="Только для администратора")
    return user


# Проверка на уровне роутера: новый эндпоинт здесь не получится случайно оставить открытым
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(admin_user)])


@router.get("/stats")
async def stats(tz: str = "Europe/Moscow", session: AsyncSession = Depends(get_session, scope="function")) -> dict:
    return await svc.overview(session, tz)


@router.get("/users")
async def users(limit: int = Query(30, ge=1, le=100), offset: int = Query(0, ge=0),
                session: AsyncSession = Depends(get_session, scope="function")) -> dict:
    return await svc.list_users(session, limit, offset)
