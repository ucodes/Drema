"""Семья: приглашения, участники, выход из дневника и его удаление."""
from __future__ import annotations

import logging
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.timeutil import utcnow
from app.models import DEFAULT_NOTIFY, Child, Invite, Membership, User
from app.services.accounts import child_members, get_membership
from app.services.photos import remove_album

log = logging.getLogger(__name__)

INVITE_DAYS = 7


def invite_link(token: str) -> str:
    return f"https://t.me/{settings.bot_username}?start=join_{token}"


def referral_link(code: str) -> str:
    return f"https://t.me/{settings.bot_username}?start=ref_{code}"


async def create_invite(session: AsyncSession, child: Child, user: User) -> str:
    token = secrets.token_urlsafe(12).replace("-", "x").replace("_", "y")[:16]
    session.add(Invite(token=token, child_id=child.id, created_by_id=user.id,
                       expires_at=utcnow() + timedelta(days=INVITE_DAYS)))
    await session.flush()
    return invite_link(token)


async def accept_invite(session: AsyncSession, token: str, user: User) -> tuple[Child | None, str]:
    inv = (await session.execute(select(Invite).where(Invite.token == token))).scalar_one_or_none()
    if inv is None or inv.expires_at < utcnow():
        return None, "Ссылка-приглашение устарела. Попросите прислать новую."
    child = await session.get(Child, inv.child_id)
    if child is None:
        return None, "Дневник не найден."
    if await get_membership(session, child.id, user.id):
        user.active_child_id = child.id
        return child, "already"
    session.add(Membership(child_id=child.id, user_id=user.id, role="member", notify=dict(DEFAULT_NOTIFY)))
    inv.used_count += 1
    user.active_child_id = child.id
    await session.flush()
    return child, "joined"


async def leave(session: AsyncSession, child_id: int, user: User) -> str:
    m = await get_membership(session, child_id, user.id)
    if m is None:
        return "Вы не участник этого дневника."
    members = await child_members(session, child_id)
    others = [(u, mm) for u, mm in members if u.id != user.id]
    child = await session.get(Child, child_id)
    if m.role == "creator":
        if not others:
            # Молча не удаляем: для этого есть отдельная кнопка с предупреждением
            return "Вы единственный участник. Если дневник больше не нужен, используйте «Удалить дневник»."
        new_u, new_m = others[0]
        new_m.role = "creator"
        child.created_by_id = new_u.id
    await session.delete(m)
    if user.active_child_id == child_id:
        user.active_child_id = None
    await session.flush()
    return "Вы вышли из дневника."


async def delete_diary(session: AsyncSession, child_id: int, user: User) -> list[tuple[User, bool]] | None:
    """Удалить дневник со всеми записями и фото. Может только создатель, иначе None.

    Возвращает бывших участников и признак «этот дневник был у него открыт» — чтобы сообщить им об удалении.
    """
    me = await get_membership(session, child_id, user.id)
    if me is None or me.role != "creator":
        return None
    members = [(u, u.active_child_id == child_id) for u, _m in await child_members(session, child_id)]
    for u, was_open in members:
        if was_open:
            u.active_child_id = None
    child = await session.get(Child, child_id)
    photo = child.photo_path
    await session.delete(child)  # сны, уход, заметки и остальное удаляет база (ON DELETE CASCADE)
    # Файл вернуть нельзя, поэтому сначала фиксируем удаление в базе
    await session.commit()
    if photo:
        try:
            (settings.media_dir / photo).unlink(missing_ok=True)
        except OSError:
            log.warning("photo %s was not removed", photo, exc_info=True)
    remove_album(child_id)
    return members


async def remove_member(session: AsyncSession, child_id: int, by_user_id: int, member_user_id: int) -> str:
    me = await get_membership(session, child_id, by_user_id)
    if me is None or me.role != "creator":
        return "Удалять участников может только создатель дневника."
    if member_user_id == by_user_id:
        return "Чтобы уйти самой, используйте «Выйти из дневника»."
    m = await get_membership(session, child_id, member_user_id)
    if m is None:
        return "Участник не найден."
    await session.delete(m)
    u = await session.get(User, member_user_id)
    if u and u.active_child_id == child_id:
        u.active_child_id = None
    await session.flush()
    return "Участник удалён."
