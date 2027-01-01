"""Отправка сообщений семье и обновление закреплённого статуса."""
from __future__ import annotations

import logging
from html import escape
from datetime import timedelta

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.common import keyboard_for
from app.bot.instance import get_bot
from app.config import settings
from app.core.texts import child_name, status_line
from app.core.timeutil import fmt_dur, utcnow
from app.models import Child, User
from app.services.accounts import child_members, get_active_child, notify_settings
from app.services.sleep_service import ChildContext, build_context

log = logging.getLogger(__name__)


def pin_text(ctx: ChildContext) -> str:
    line = status_line(ctx.child.name, ctx.child.gender, ctx.state, ctx.suggestion, ctx.now, ctx.tz)
    if ctx.state.status == "unknown":
        return "📌 " + line
    extra = []
    if ctx.state.day_wake is not None and not ctx.state.night_open:
        exp = ctx.expected_awake()
        done = ctx.awake_today()
        extra.append(f"За день бодрствует {fmt_dur(done)} из ~{fmt_dur(exp)}")
    if ctx.special:
        extra.append("Особый день — подсказки мягче")
    return "\n".join([line, *extra])


async def notify_family(session: AsyncSession, child: Child, actor_id: int, text: str) -> None:
    """Тихое сообщение остальным участникам: «Светлана: Аня уснула в 17:55»."""
    bot = get_bot()
    for user, m in await child_members(session, child.id):
        if user.id == actor_id or not user.onboarding_done:
            continue
        if user.notify_all_off or not notify_settings(m).get("family", True):
            continue
        try:
            await bot.send_message(user.id, text, disable_notification=True)
        except (TelegramForbiddenError, TelegramBadRequest) as e:
            log.info("family notify failed for %s: %s", user.id, e)


async def update_pin(session: AsyncSession, user: User, ctx: ChildContext | None = None, force: bool = False) -> None:
    """Обновить закреп. Не чаще раза в pin_min_interval_sec (кроме force) и только при изменении текста."""
    if not user.onboarding_done:
        return
    now = utcnow()
    if not force and user.pinned_updated_at and now - user.pinned_updated_at < timedelta(
            seconds=settings.pin_min_interval_sec):
        return
    if ctx is None:
        child = await get_active_child(session, user)
        if child is None:
            return
        ctx = await build_context(session, child, now)
    text = pin_text(ctx)
    if text == user.pinned_text and user.pinned_message_id:
        return
    bot = get_bot()

    async def send_new() -> bool:
        try:
            msg = await bot.send_message(user.id, text, disable_notification=True)
            await bot.pin_chat_message(user.id, msg.message_id, disable_notification=True)
            user.pinned_message_id = msg.message_id
            return True
        except (TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter) as e2:
            log.info("pin failed for %s: %s", user.id, e2)
            return False

    if user.pinned_message_id:
        try:
            await bot.edit_message_text(text=text, chat_id=user.id, message_id=user.pinned_message_id)
        except (TelegramRetryAfter, TelegramForbiddenError):
            return
        except TelegramBadRequest as e:
            if "not modified" not in str(e).lower() and not await send_new():
                return
    elif not await send_new():
        return
    user.pinned_text = text
    user.pinned_updated_at = now
    await session.flush()


async def refresh_child_pins(session: AsyncSession, child: Child, force: bool = True) -> None:
    """Обновить закреп всем участникам, у кого этот ребёнок активный."""
    ctx = await build_context(session, child)
    for user, _m in await child_members(session, child.id):
        if user.active_child_id == child.id:
            await update_pin(session, user, ctx, force=force)


async def after_diary_deleted(session: AsyncSession, name: str | None, actor: User,
                              members: list[tuple[User, bool]]) -> None:
    """Сообщить бывшим участникам об удалении и убрать из чата статус и кнопки удалённого дневника."""
    bot = get_bot()
    title = escape(child_name(name))
    for user, was_open in members:
        text = (f"🗑 Дневник {title} удалён." if user.id == actor.id else
                f"🗑 {escape(actor.first_name or 'Создатель')}: дневник {title} удалён вместе со всеми записями.")
        try:
            if not was_open:
                await bot.send_message(user.id, text)
                continue
            nxt = await get_active_child(session, user)
            if nxt is not None:
                ctx = await build_context(session, nxt)
                user.keyboard_mode = "night" if ctx.state.night_open else "day"
                await bot.send_message(user.id, f"{text}\nТеперь открыт дневник {escape(child_name(nxt.name))}.",
                                       reply_markup=keyboard_for(ctx))
                await update_pin(session, user, ctx, force=True)
                continue
            pinned, user.pinned_message_id, user.pinned_text = user.pinned_message_id, None, None
            await bot.send_message(user.id, f"{text}\nЧтобы начать новый, нажмите /start.",
                                   reply_markup=ReplyKeyboardRemove())
            if pinned:
                await bot.unpin_chat_message(user.id, message_id=pinned)
        except Exception:  # noqa: BLE001 — дневник уже удалён, недоступный Telegram этого не отменяет
            log.info("diary deletion notice failed for %s", user.id, exc_info=True)
