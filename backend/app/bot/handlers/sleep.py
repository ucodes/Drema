"""Отметки сна кнопками: Уснул / Проснулся / Укладываем / Снова уснул / Просыпался на пару минут."""
from __future__ import annotations

from datetime import date, timedelta

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.bot import keyboards as kb
from app.bot.common import NEED_START, ensure_keyboard, keyboard_for, load_ctx
from app.bot.states import Input
from app.core.norms import disclaimer
from app.core.parser import parse_time_only
from app.core.summaries import day_summary, morning_message
from app.core.texts import child_name, verb
from app.core.timeutil import fmt_dur, fmt_hm, local_date, utcnow
from app.db import session_scope
from app.models import DayRating, User
from app.services import sleep_service as svc
from app.services.accounts import get_membership, notify_settings
from app.services.notify import notify_family, refresh_child_pins
from app.services.sleep_service import ActionResult, ChildContext, to_domain

router = Router(name="sleep")


# ---------- построение ответов ----------

def _fell_text(ctx: ChildContext, res: ActionResult) -> str:
    g, nm = ctx.child.gender, child_name(ctx.child.name)
    s = f"😴 {nm} {verb(g, 'fell')} в {fmt_hm(res.sleep.start_at, ctx.tz)}"
    if res.prev_awake_min is not None and res.prev_awake_min < 16 * 60:
        s += f" ({verb(g, 'was_awake')} {fmt_dur(res.prev_awake_min)})"
    if res.settle_min is not None:
        s += f"\nЗасыпание заняло {fmt_dur(res.settle_min)}"
    return s


def family_line(user: User, text: str) -> str:
    first = text.split("\n")[0]
    for emoji in ("😴 ", "☀️ ", "🌗 ", "👀 ", "🧸 "):
        first = first.replace(emoji, "")
    return f"{user.first_name or 'Семья'}: {first}"


async def _after_action(session, message: Message, user: User, ctx_before: ChildContext, res: ActionResult,
                        text: str, markup) -> None:
    await message.answer(text, reply_markup=markup)
    await notify_family(session, ctx_before.child, user.id, family_line(user, text))
    ctx = await svc.build_context(session, ctx_before.child)
    await ensure_keyboard(message, user, ctx)
    await refresh_child_pins(session, ctx.child)


async def _send_night_start(session, message: Message, user: User, ctx: ChildContext, res: ActionResult) -> None:
    """Засыпание на ночь: итог дня + «До утра напоминаний не будет» + опрос про день."""
    notify = notify_settings(await get_membership(session, ctx.child.id, user.id))
    summary = day_summary(ctx.state.naps_today, ctx.state.day_wake, res.sleep.start_at, ctx.now)
    await message.answer(summary + "\n\n🌙 До утра напоминаний не будет. Спокойной ночи!")
    if notify.get("polls", True):
        d = local_date(ctx.now, ctx.tz).isoformat()
        await message.answer("Как прошёл день?", reply_markup=kb.rating_kb("day", d))


async def _send_morning(session, message: Message, user: User, ctx: ChildContext, res: ActionResult) -> None:
    fresh = await svc.build_context(session, ctx.child)
    night = to_domain(res.sleep)
    yesterday_naps = [s for s in ctx.sleeps if not s.is_night and s.start and night.start
                      and night.start - timedelta(hours=16) <= s.start < night.start]
    notify = notify_settings(await get_membership(session, ctx.child.id, user.id))
    if notify.get("morning_summary", True):
        text = morning_message(night, yesterday_naps, ctx.child.name, ctx.child.gender, ctx.tz, fresh.now,
                               fresh.suggestion, fresh.norm)
    else:
        text = f"☀️ {child_name(ctx.child.name)} {verb(ctx.child.gender, 'woke')} в {fmt_hm(night.end, ctx.tz)}."
    await message.answer(text, reply_markup=kb.mark_actions("end", res.sleep.id, "night_end", res.sleep.id))
    await notify_family(session, ctx.child, user.id,
                        f"{user.first_name or 'Семья'}: {child_name(ctx.child.name)} {verb(ctx.child.gender, 'woke')} "
                        f"в {fmt_hm(night.end, ctx.tz)}, ночь {fmt_dur(night.net_minutes(fresh.now))}")
    if notify.get("polls", True):
        d = local_date(night.start, ctx.tz).isoformat()
        await message.answer("Как прошла ночь?", reply_markup=kb.rating_kb("night", d))
    await ensure_keyboard(message, user, fresh)
    await refresh_child_pins(session, fresh.child)


# ---------- кнопки ----------

@router.message(F.text.in_(kb.FELL))
async def on_fell(message: Message) -> None:
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        res = await svc.fall_asleep(s, ctx, user.id, utcnow())
        await _handle_fell(s, message, user, ctx, res)


async def _handle_fell(s, message: Message, user: User, ctx: ChildContext, res: ActionResult) -> None:
    if res.kind == "noop":
        await message.answer(res.message or "Уже отмечено.", reply_markup=keyboard_for(ctx))
        return
    if res.kind == "fell_again":
        await _handle_fell_again(s, message, user, ctx, res)
        return
    text = _fell_text(ctx, res)
    markup = kb.mark_actions("start", res.sleep.id, "start", res.sleep.id)
    await message.answer(text, reply_markup=markup)
    await notify_family(s, ctx.child, user.id, family_line(user, text))
    if res.night_started:
        await _send_night_start(s, message, user, ctx, res)
    fresh = await svc.build_context(s, ctx.child)
    await ensure_keyboard(message, user, fresh)
    await refresh_child_pins(s, fresh.child)


@router.message(F.text.in_(kb.WOKE))
async def on_woke(message: Message) -> None:
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        res = await svc.wake_up(s, ctx, user.id, utcnow())
        await _handle_woke(s, message, user, ctx, res)


async def _handle_woke(s, message: Message, user: User, ctx: ChildContext, res: ActionResult) -> None:
    g, nm = ctx.child.gender, child_name(ctx.child.name)
    if res.kind == "noop":
        await message.answer(res.message or "Нечего отмечать.", reply_markup=keyboard_for(ctx))
        return
    if res.kind == "night_end":
        await _send_morning(s, message, user, ctx, res)
        return
    if res.kind == "night_waking":
        w = res.waking
        extra = [[InlineKeyboardButton(text="☀️ Это уже утро", callback_data=f"morning:{res.sleep.id}")]]
        if res.offer_evening:
            extra.insert(0, [InlineKeyboardButton(text="🌆 Это был вечерний сон", callback_data=f"evening:{res.sleep.id}")])
        text = (f"🌗 {nm} {verb(g, 'woke')} ночью в {fmt_hm(w.start_at, ctx.tz)}.\n"
                f"Когда {'уснёт' if g != 'f' else 'уснёт'} — нажмите «{verb(g, 'fell_again', cap=True)}».")
        await _after_action(s, message, user, ctx, res, text, kb.mark_actions("wstart", w.id, "waking", w.id, extra))
        return
    # дневной сон
    fresh = await svc.build_context(s, ctx.child)
    text = (f"☀️ {nm} {verb(g, 'woke')} в {fmt_hm(res.sleep.end_at, ctx.tz)}, "
            f"{verb(g, 'slept')} {fmt_dur(res.duration_min)}")
    if fresh.suggestion is not None:
        what = "На ночь" if fresh.suggestion.is_night else "Следующий сон"
        text += f"\n{what} ~в {fmt_hm(fresh.suggestion.at, ctx.tz)} (окно {fmt_dur(fresh.suggestion.window_min)})"
    await _after_action(s, message, user, ctx, res, text, kb.mark_actions("end", res.sleep.id, "end", res.sleep.id))


@router.message(F.text.in_(kb.FELL_AGAIN))
async def on_fell_again(message: Message) -> None:
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        res = await svc.fall_again(s, ctx, user.id, utcnow())
        if res.kind == "fell":
            await _handle_fell(s, message, user, ctx, res)
            return
        await _handle_fell_again(s, message, user, ctx, res)


async def _handle_fell_again(s, message: Message, user: User, ctx: ChildContext, res: ActionResult) -> None:
    if res.kind == "noop":
        await message.answer(res.message or "Уже спит.", reply_markup=keyboard_for(ctx))
        return
    g = ctx.child.gender
    text = (f"😴 {child_name(ctx.child.name)} {verb(g, 'fell_again')} в {fmt_hm(res.waking.end_at, ctx.tz)} "
            f"(не спал{'а' if g == 'f' else '' if g == 'm' else '(а)'} {fmt_dur(res.duration_min)})")
    await _after_action(s, message, user, ctx, res, text, kb.mark_actions("wend", res.waking.id, "again", res.waking.id))


@router.message(F.text.in_(kb.WOKE_SHORT))
async def on_short(message: Message) -> None:
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        res = await svc.short_waking(s, ctx, user.id, utcnow())
        if res.kind == "noop":
            await message.answer(res.message, reply_markup=keyboard_for(ctx))
            return
        text = (f"👀 Отметила: {verb(ctx.child.gender, 'woke_short')} на пару минут в "
                f"{fmt_hm(res.waking.end_at, ctx.tz)}. Ночь продолжается 🌙")
        await _after_action(s, message, user, ctx, res, text, kb.mark_actions("wend", res.waking.id, "waking", res.waking.id))


@router.message(F.text == kb.SETTLE)
async def on_settle(message: Message) -> None:
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        res = await svc.start_settling(s, ctx, user.id, utcnow())
        if res.kind == "noop":
            await message.answer(res.message, reply_markup=keyboard_for(ctx))
            return
        text = f"🧸 Начали укладывать в {fmt_hm(res.sleep.settle_start_at, ctx.tz)}… Спокойного укладывания"
        await message.answer(text, reply_markup=kb.cancel_settle(res.sleep.id))
        await notify_family(s, ctx.child, user.id, family_line(user, text))
        await refresh_child_pins(s, ctx.child)


@router.message(F.text == kb.WHEN)
async def on_when(message: Message) -> None:
    from app.services.subscription import is_premium_child

    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        premium = await is_premium_child(s, ctx.child)
        await message.answer(when_text(ctx, premium), reply_markup=keyboard_for(ctx))


TYPE_LABELS = {"first": "Первое окно", "regular": "Окно", "after_short": "После короткого сна",
               "before_night": "Перед ночью"}


def when_text(ctx: ChildContext, premium: bool) -> str:
    st, tzn = ctx.state, ctx.tz
    lines = ["⏰ <b>Когда укладывать</b>"]
    if st.status in ("sleeping", "night_waking"):
        lines.append(f"Сейчас {child_name(ctx.child.name)} спит. После пробуждения подскажу время следующего сна.")
    elif st.status == "settling":
        lines.append("Сейчас идёт укладывание. Нажмите «Уснул», когда малыш заснёт.")
    elif ctx.suggestion is None:
        lines.append("Отметьте пробуждение — и я посчитаю, когда укладывать.")
    else:
        sg = ctx.suggestion
        awake = (ctx.now - st.since).total_seconds() / 60 if st.since else 0
        lines.append(f"Бодрствует {fmt_dur(awake)} (с {fmt_hm(st.since, tzn)}).")
        what = "Ночной сон" if sg.is_night else "Следующий сон"
        basis = "личное окно" if sg.based_on == "personal" else "ориентир по возрасту"
        lines.append(f"{what} ~в <b>{fmt_hm(sg.at, tzn)}</b> (окно {fmt_dur(sg.window_min)}, {basis}).")
    if premium:
        plan = ctx.plan()
        if plan:
            lines.append("\n<b>Окна сегодня</b>")
            for p in plan:
                label = TYPE_LABELS.get(p["type"], "Окно")
                if p.get("done"):
                    lines.append(f"✓ {label}: {fmt_dur(p['actual'])}")
                else:
                    lines.append(f"• {label}: ~{fmt_dur(p['planned'])} → сон ~в {p['sleep_at'] // 60:02d}:{p['sleep_at'] % 60:02d}")
        if ctx.looking:
            lines.append("\n👀 Присматриваюсь к ритму малыша: через 3 дня отметок окна станут личными.")
        if ctx.special:
            lines.append("🗓 Сегодня особый день — окна чуть короче, подсказки мягче.")
    else:
        lines.append("\n⭐ План окон на весь день и подсказки — по подписке.")
    lines.append(f"\n<i>{disclaimer()}</i>")
    return "\n".join(lines)


# ---------- inline-кнопки после отметки ----------

@router.callback_query(F.data.startswith("adj:"))
async def cb_adjust(cq: CallbackQuery) -> None:
    _, target, obj_id, minutes = cq.data.split(":")
    async with session_scope() as s:
        loaded = await load_ctx(s, cq.from_user)
        if loaded is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        user, ctx = loaded
        at = utcnow() - timedelta(minutes=int(minutes))
        err = await svc.adjust_time(s, ctx.child.id, target, int(obj_id), at)
        if err:
            await cq.answer(err, show_alert=True)
            return
        await cq.answer("Исправлено")
        await cq.message.edit_text(f"{cq.message.html_text}\n✏️ Исправлено на {fmt_hm(at, ctx.tz)}",
                                   reply_markup=cq.message.reply_markup)
        await refresh_child_pins(s, ctx.child)


@router.callback_query(F.data.startswith("own:"))
async def cb_own(cq: CallbackQuery, state: FSMContext) -> None:
    _, target, obj_id = cq.data.split(":")
    await state.set_state(Input.own_time)
    await state.update_data(target=target, obj_id=int(obj_id))
    await cq.answer()
    await cq.message.answer("Напишите время: например <b>14:20</b> или «10 минут назад».")


@router.message(Input.own_time, F.text)
async def on_own_time(message: Message, state: FSMContext) -> None:
    data = await state.get_data()
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await state.clear()
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        at, options = parse_time_only(message.text, utcnow(), ctx.tz)
        if at is None and options:
            at = options[0]
        if at is None:
            await message.answer("Не поняла время 🙈 Напишите, например, 14:20 или «15 минут назад».")
            return
        err = await svc.adjust_time(s, ctx.child.id, data["target"], data["obj_id"], at)
        await state.clear()
        if err:
            await message.answer(err)
            return
        fresh = await svc.build_context(s, ctx.child)
        await message.answer(f"✏️ Готово, время — {fmt_hm(at, ctx.tz)}", reply_markup=keyboard_for(fresh))
        await refresh_child_pins(s, ctx.child)


@router.callback_query(F.data.startswith("undo:"))
async def cb_undo(cq: CallbackQuery) -> None:
    _, what, obj_id = cq.data.split(":")
    async with session_scope() as s:
        loaded = await load_ctx(s, cq.from_user)
        if loaded is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        user, ctx = loaded
        msg = await svc.undo(s, ctx.child.id, what, int(obj_id))
        await cq.answer(msg)
        await cq.message.edit_text(f"<s>{cq.message.html_text}</s>\n↩️ {msg}")
        fresh = await svc.build_context(s, ctx.child)
        await ensure_keyboard(cq.message, user, fresh)
        await refresh_child_pins(s, ctx.child)


@router.callback_query(F.data.startswith("fix:"))
async def cb_fix(cq: CallbackQuery) -> None:
    _, target, obj_id = cq.data.split(":")
    undo_what = {"start": "start", "end": "end", "wstart": "waking", "wend": "again", "settle": "settle"}.get(target, "start")
    await cq.message.edit_reply_markup(reply_markup=kb.mark_actions(target, int(obj_id), undo_what, int(obj_id)))
    await cq.answer()


@router.callback_query(F.data == "bulk")
async def cb_bulk(cq: CallbackQuery) -> None:
    await cq.answer()
    await cq.message.answer(
        "📝 Напишите несколько отметок одним сообщением, каждую с новой строки:\n\n"
        "<code>уснул в 10:15\nпроснулся в 11:40\nспал с 13 до 14:30\nвчера уснул на ночь в 20:30</code>\n\n"
        "Или допишите сны в приложении.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[kb.webapp_button("📱 Дописать в приложении", "past")]]),
    )


@router.callback_query(F.data.startswith("morning:"))
async def cb_morning(cq: CallbackQuery) -> None:
    sleep_id = int(cq.data.split(":")[1])
    async with session_scope() as s:
        loaded = await load_ctx(s, cq.from_user)
        if loaded is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        user, ctx = loaded
        res = await svc.end_night_as_morning(s, ctx.child.id, sleep_id)
        await cq.answer()
        if res.kind == "noop":
            await cq.message.answer(res.message)
            return
        await cq.message.edit_reply_markup(reply_markup=None)
        await _send_morning(s, cq.message, user, ctx, res)


@router.callback_query(F.data.startswith("evening:"))
async def cb_evening(cq: CallbackQuery) -> None:
    sleep_id = int(cq.data.split(":")[1])
    async with session_scope() as s:
        loaded = await load_ctx(s, cq.from_user)
        if loaded is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        user, ctx = loaded
        res = await svc.mark_evening(s, ctx.child.id, sleep_id)
        await cq.answer()
        if res.kind == "noop":
            await cq.message.answer(res.message)
            return
        await cq.message.edit_reply_markup(reply_markup=None)
        fresh = await svc.build_context(s, ctx.child)
        text = f"🌆 Записала как вечерний сон: {fmt_dur(res.duration_min)}. Ночь ещё впереди."
        if fresh.suggestion:
            text += f"\nНа ночь ~в {fmt_hm(fresh.suggestion.at, ctx.tz)}"
        await cq.message.answer(text)
        await ensure_keyboard(cq.message, user, fresh)
        await refresh_child_pins(s, ctx.child)


@router.callback_query(F.data.startswith("rate:"))
async def cb_rate(cq: CallbackQuery) -> None:
    _, part, on_date, rating = cq.data.split(":")
    async with session_scope() as s:
        loaded = await load_ctx(s, cq.from_user)
        if loaded is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        user, ctx = loaded
        stmt = pg_insert(DayRating).values(child_id=ctx.child.id, user_id=user.id, on_date=date.fromisoformat(on_date),
                                           part=part, rating=rating)
        stmt = stmt.on_conflict_do_update(constraint="uq_day_rating", set_={"rating": rating})
        await s.execute(stmt)
    labels = {"calm": "спокойно", "medium": "средне", "hard": "тяжело"}
    await cq.message.edit_text(f"Спасибо! {'День' if part == 'day' else 'Ночь'} — {labels.get(rating, rating)}. "
                               f"{'Отдыхайте 💛' if rating == 'hard' else ''}")
    await cq.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(cq: CallbackQuery) -> None:
    await cq.answer("Приложение откроется, когда WEBAPP_URL будет https", show_alert=True)
