"""Текстовые отметки задним числом и голосовые (заглушка)."""
from __future__ import annotations

from datetime import datetime

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot import keyboards as kb
from app.bot.common import NEED_START, ensure_keyboard, keyboard_for, load_ctx
from app.core.parser import ParsedEvent, describe, parse_message
from app.core.texts import child_name, verb
from app.core.timeutil import fmt_dur, utcnow
from app.db import session_scope
from app.services import sleep_service as svc
from app.services.notify import notify_family, refresh_child_pins
from app.services.sleep_service import ChildContext
from app.services.voice import VoiceNotAvailable, transcribe

router = Router(name="text_input")

HELP = (
    "Я понимаю отметки текстом, например:\n"
    "• <code>уснул в 14:20</code>\n"
    "• <code>проснулась 10 минут назад</code>\n"
    "• <code>спал с 13 до 14:30</code>\n"
    "• <code>начали укладывать в 21:00</code>\n"
    "• <code>вчера уснул на ночь в 20:30</code>\n\n"
    "Можно несколько строк сразу. Или пользуйтесь кнопками внизу."
)


async def apply_event(s, ctx: ChildContext, user_id: int, ev: ParsedEvent) -> tuple[str, str | None, int | None]:
    """Применить распознанное событие. Возвращает (текст, target для «Исправить», id)."""
    g, nm = ctx.child.gender, child_name(ctx.child.name)
    if ev.action == "slept":
        try:
            s_ = await svc.add_sleep(s, ctx, user_id, ev.start, ev.end, kind=ev.kind_hint, source="text")
        except svc.SleepOverlap as e:
            return "⚠️ " + e.message(ctx.tz), None, None
        return (f"✅ Записала: {verb(g, 'slept')} с {describe(ev.start, ctx.tz, ctx.now)} до "
                f"{describe(ev.end, ctx.tz, ctx.now)} ({fmt_dur((ev.end - ev.start).total_seconds() / 60)})",
                "start", s_.id)
    if ev.action == "fell":
        res = await svc.fall_asleep(s, ctx, user_id, ev.at, source="text", kind_hint=ev.kind_hint)
        if res.kind == "noop":
            return res.message or "Уже спит.", None, None
        if res.kind == "fell_again":
            return f"✅ Записала: {verb(g, 'fell_again')} в {describe(ev.at, ctx.tz, ctx.now)}", "wend", res.waking.id
        night = " на ночь" if res.night_started else ""
        return f"✅ Записала: {nm} {verb(g, 'fell')}{night} в {describe(ev.at, ctx.tz, ctx.now)}", "start", res.sleep.id
    if ev.action == "woke":
        res = await svc.wake_up(s, ctx, user_id, ev.at)
        if res.kind == "noop":
            return res.message or "Нечего отмечать.", None, None
        if res.kind == "night_waking":
            return (f"✅ Записала ночное пробуждение в {describe(ev.at, ctx.tz, ctx.now)}. "
                    f"Если это уже утро — напишите «проснулся» ещё раз."), "wstart", res.waking.id
        return f"✅ Записала: {nm} {verb(g, 'woke')} в {describe(ev.at, ctx.tz, ctx.now)}", "end", res.sleep.id
    if ev.action == "settle":
        res = await svc.start_settling(s, ctx, user_id, ev.at)
        if res.kind == "noop":
            return res.message, None, None
        return f"✅ Записала: начали укладывать в {describe(ev.at, ctx.tz, ctx.now)}", "settle", res.sleep.id
    if ev.action == "woke_short":
        res = await svc.short_waking(s, ctx, user_id, ev.at)
        if res.kind == "noop":
            return res.message, None, None
        return f"✅ Записала короткое пробуждение в {describe(ev.at, ctx.tz, ctx.now)}", "wend", res.waking.id
    return "Не поняла 🙈", None, None


@router.message(F.voice)
async def on_voice(message: Message) -> None:
    """Точка расширения: распознавание речи → тот же текстовый парсер."""
    try:
        text = await transcribe(message.voice.file_id)
    except VoiceNotAvailable:
        await message.answer("🎙 Голосовые отметки скоро появятся! Пока напишите текстом, например «уснул в 14:20».")
        return
    await message.answer(f"🎙 Распознала: «{text}». Отправьте это текстом, чтобы записать.")


@router.message(StateFilter(None), F.text & ~F.text.startswith("/"))
async def on_text(message: Message, state: FSMContext) -> None:
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        events = parse_message(message.text, utcnow(), ctx.tz)
        if not events:
            await message.answer(HELP, reply_markup=keyboard_for(ctx))
            return
        pending = []
        for ev in sorted(events, key=lambda e: (e.at or e.start or utcnow())):
            if ev.ambiguous:
                pending.append(ev)
                continue
            ctx = await svc.build_context(s, ctx.child)
            text, target, obj_id = await apply_event(s, ctx, user.id, ev)
            await message.answer(text, reply_markup=kb.fix_button(target, obj_id) if target else None)
            if target:
                await notify_family(s, ctx.child, user.id, f"{user.first_name or 'Семья'}: {text.replace('✅ Записала: ', '')}")
        if pending:
            await _ask_ambiguous(message, state, ctx, pending)
        fresh = await svc.build_context(s, ctx.child)
        await ensure_keyboard(message, user, fresh)
        await refresh_child_pins(s, ctx.child)


def _ev_to_dict(ev: ParsedEvent) -> dict:
    opts = []
    for o in ev.options:
        if isinstance(o, tuple):
            opts.append([o[0].isoformat(), o[1].isoformat()])
        else:
            opts.append(o.isoformat())
    return {"action": ev.action, "kind_hint": ev.kind_hint, "options": opts, "raw": ev.raw}


async def _ask_ambiguous(message: Message, state: FSMContext, ctx: ChildContext, pending: list[ParsedEvent]) -> None:
    data = await state.get_data()
    amb = list(data.get("amb", []))
    for ev in pending:
        idx = len(amb)
        amb.append(_ev_to_dict(ev))
        rows = []
        for j, o in enumerate(ev.options):
            if isinstance(o, tuple):
                label = f"{describe(o[0], ctx.tz, ctx.now)}–{describe(o[1], ctx.tz, ctx.now)}"
            else:
                label = describe(o, ctx.tz, ctx.now)
            rows.append([(label, f"amb:{idx}:{j}")])
        rows.append([("Отмена", f"amb:{idx}:x")])
        await message.answer(f"🤔 «{ev.raw}» — какое время вы имели в виду?", reply_markup=kb.ikb(rows))
    await state.update_data(amb=amb[-20:] if len(amb) > 20 else amb)


@router.callback_query(F.data.startswith("amb:"))
async def cb_ambiguous(cq: CallbackQuery, state: FSMContext) -> None:
    _, idx, choice = cq.data.split(":")
    data = await state.get_data()
    amb = data.get("amb", [])
    i = int(idx)
    if choice == "x" or i >= len(amb):
        await cq.message.edit_text("Отменено.")
        await cq.answer()
        return
    item = amb[i]
    opt = item["options"][int(choice)]
    ev = ParsedEvent(action=item["action"], kind_hint=item.get("kind_hint"), raw=item.get("raw", ""))
    if isinstance(opt, list):
        ev.start, ev.end = datetime.fromisoformat(opt[0]), datetime.fromisoformat(opt[1])
    else:
        ev.at = datetime.fromisoformat(opt)
    async with session_scope() as s:
        loaded = await load_ctx(s, cq.from_user)
        if loaded is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        user, ctx = loaded
        text, target, obj_id = await apply_event(s, ctx, user.id, ev)
        await cq.message.edit_text(text, reply_markup=kb.fix_button(target, obj_id) if target else None)
        if target:
            await notify_family(s, ctx.child, user.id, f"{user.first_name or 'Семья'}: {text.replace('✅ Записала: ', '')}")
        fresh = await svc.build_context(s, ctx.child)
        await ensure_keyboard(cq.message, user, fresh)
        await refresh_child_pins(s, ctx.child)
    await cq.answer()
