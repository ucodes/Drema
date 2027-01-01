"""Семья: приглашение по ссылке, участники, выход из дневника и его удаление."""
from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message, ReplyKeyboardRemove

from app.bot import keyboards as kb
from app.bot.common import NEED_START, keyboard_for, load
from app.bot.instance import get_bot
from app.core.texts import child_name
from app.db import session_scope
from app.models import Child
from app.services.accounts import child_members, get_active_child, get_membership
from app.services.family import create_invite, delete_diary, leave, remove_member
from app.services.notify import after_diary_deleted
from app.services.sleep_service import build_context
from app.services.subscription import is_premium_child

router = Router(name="family")


@router.message(Command("family"))
@router.callback_query(F.data == "fam:menu")
async def fam_menu(event: Message | CallbackQuery) -> None:
    msg = event.message if isinstance(event, CallbackQuery) else event
    async with session_scope() as s:
        user, child = await load(s, event.from_user)
        if child is None:
            await msg.answer(NEED_START)
            return
        me = await get_membership(s, child.id, user.id)
        members = await child_members(s, child.id)
        lines = [f"👨‍👩‍👧 <b>Семья дневника {child_name(child.name)}</b>"]
        rows = [[("➕ Пригласить по ссылке", "fam:invite")]]
        for u, m in members:
            role = "создатель" if m.role == "creator" else "участник"
            lines.append(f"• {u.first_name or 'Без имени'} — {role}{' (вы)' if u.id == user.id else ''}")
            if me.role == "creator" and u.id != user.id:
                rows.append([(f"✖️ Удалить {u.first_name or u.id}", f"fam:rm:{u.id}")])
        if len(members) > 1:
            rows.append([("🚪 Выйти из дневника", "fam:leave")])
        if me.role == "creator":
            rows.append([("🗑 Удалить дневник", f"fam:del:{child.id}")])
        lines.append("\nУчастники видят всё и могут отмечать. Остальным приходит тихое сообщение об отметке.")
        await msg.answer("\n".join(lines), reply_markup=kb.ikb(rows))
    if isinstance(event, CallbackQuery):
        await event.answer()


@router.callback_query(F.data == "fam:invite")
async def fam_invite(cq: CallbackQuery) -> None:
    async with session_scope() as s:
        user, child = await load(s, cq.from_user)
        if child is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        if not await is_premium_child(s, child):
            await cq.message.answer("👨‍👩‍👧 Семейный дневник доступен по подписке.", reply_markup=kb.pay_kb())
            await cq.answer()
            return
        link = await create_invite(s, child, user)
    await cq.message.answer(
        f"Перешлите эту ссылку близким — она действует 7 дней:\n{link}\n\n"
        f"После перехода они увидят дневник {child_name(child.name)} и смогут отмечать сон.",
        disable_web_page_preview=True)
    await cq.answer()


@router.callback_query(F.data.startswith("fam:rm:"))
async def fam_rm_confirm(cq: CallbackQuery) -> None:
    uid = cq.data.split(":")[2]
    await cq.message.answer("Удалить участника из дневника?", reply_markup=kb.ikb([
        [("Да, удалить", f"fam:rmy:{uid}"), ("Отмена", "fam:cancel")]]))
    await cq.answer()


@router.callback_query(F.data.startswith("fam:rmy:"))
async def fam_rm(cq: CallbackQuery) -> None:
    uid = int(cq.data.split(":")[2])
    async with session_scope() as s:
        user, child = await load(s, cq.from_user)
        if child is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        msg = await remove_member(s, child.id, user.id, uid)
    await cq.message.edit_text(msg)
    if msg == "Участник удалён.":
        try:
            await get_bot().send_message(uid, f"Вас удалили из дневника {child_name(child.name)}.",
                                         reply_markup=ReplyKeyboardRemove())
        except Exception:  # noqa: BLE001
            pass
    await cq.answer()


@router.callback_query(F.data == "fam:leave")
async def fam_leave_confirm(cq: CallbackQuery) -> None:
    async with session_scope() as s:
        user, child = await load(s, cq.from_user)
        if child is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        m = await get_membership(s, child.id, user.id)
    warn = ("Вы создатель: права создателя перейдут следующему участнику." if m.role == "creator"
            else "Записи останутся у семьи.")
    await cq.message.answer(f"Точно выйти из дневника {child_name(child.name)}? {warn}", reply_markup=kb.ikb([
        [("Да, выйти", "fam:leavey"), ("Отмена", "fam:cancel")]]))
    await cq.answer()


@router.callback_query(F.data == "fam:leavey")
async def fam_leave(cq: CallbackQuery) -> None:
    async with session_scope() as s:
        user, child = await load(s, cq.from_user)
        if child is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        msg = await leave(s, child.id, user)
        nxt = await get_active_child(s, user)
        await cq.message.edit_text(msg)
        if nxt is None:
            user.onboarding_done = False
            await cq.message.answer("Чтобы начать новый дневник, нажмите /start.", reply_markup=ReplyKeyboardRemove())
        else:
            ctx = await build_context(s, nxt)
            await cq.message.answer(f"Теперь открыт дневник {child_name(nxt.name)}.", reply_markup=keyboard_for(ctx))
    await cq.answer()


# Номер дневника едет в кнопке: пока она висит в чате, открытым может стать дневник другого ребёнка.

@router.callback_query(F.data.startswith("fam:del:"))
async def fam_delete_confirm(cq: CallbackQuery) -> None:
    child_id = int(cq.data.split(":")[2])
    async with session_scope() as s:
        m = await get_membership(s, child_id, cq.from_user.id)
        if m is None or m.role != "creator":
            await cq.answer("Удалить дневник может только его создатель", show_alert=True)
            return
        child = await s.get(Child, child_id)
        others = [escape(u.first_name or "Без имени") for u, _m in await child_members(s, child_id)
                  if u.id != cq.from_user.id]
    text = (f"🗑 Удалить дневник <b>{escape(child_name(child.name))}</b> навсегда?\n\n"
            "Пропадут все записи: сон, уход, рост, зубки, заметки и фото. Восстановить их будет нельзя.")
    if others:
        text += f"\n\nДневник исчезнет и у остальных участников: {', '.join(others)}."
    await cq.message.answer(text, reply_markup=kb.ikb([
        [("Да, удалить навсегда", f"fam:dely:{child_id}")], [("Отмена", "fam:cancel")]]))
    await cq.answer()


@router.callback_query(F.data.startswith("fam:dely:"))
async def fam_delete(cq: CallbackQuery) -> None:
    child_id = int(cq.data.split(":")[2])
    async with session_scope() as s:
        user, _ = await load(s, cq.from_user)
        child = await s.get(Child, child_id)
        members = await delete_diary(s, child_id, user) if child else None
        if members is None:
            await cq.message.edit_text("Дневник уже удалён, или вы больше не его создатель.")
        else:
            await cq.message.edit_reply_markup(reply_markup=None)
            await after_diary_deleted(s, child.name, user, members)
    await cq.answer()


@router.callback_query(F.data == "fam:cancel")
async def fam_cancel(cq: CallbackQuery) -> None:
    await cq.message.edit_text("Отменено.")
    await cq.answer()
