"""Общие помощники обработчиков."""
from __future__ import annotations

from aiogram.types import Message, User as TgUser
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards import day_keyboard, night_keyboard
from app.models import Child, User
from app.services.accounts import get_active_child, get_or_create_user
from app.services.sleep_service import ChildContext, build_context

NEED_START = "Сначала давайте познакомимся — нажмите /start 🙂"


async def load(session: AsyncSession, tg: TgUser) -> tuple[User, Child | None]:
    user, _ = await get_or_create_user(session, tg.id, tg.first_name or "", tg.username)
    child = await get_active_child(session, user) if user.onboarding_done else None
    return user, child


async def load_ctx(session: AsyncSession, tg: TgUser) -> tuple[User, ChildContext] | None:
    user, child = await load(session, tg)
    if child is None:
        return None
    return user, await build_context(session, child)


def keyboard_for(ctx: ChildContext):
    return night_keyboard(ctx.child.gender) if ctx.state.night_open else day_keyboard(ctx.child.gender)


async def ensure_keyboard(message: Message, user: User, ctx: ChildContext, silent: bool = False) -> None:
    """Переключить клавиатуру день/ночь, если режим изменился."""
    mode = "night" if ctx.state.night_open else "day"
    if user.keyboard_mode == mode:
        return
    user.keyboard_mode = mode
    text = "🌙 Кнопки внизу теперь ночные" if mode == "night" else "☀️ Кнопки снова дневные"
    await message.answer(text, reply_markup=keyboard_for(ctx), disable_notification=silent)
