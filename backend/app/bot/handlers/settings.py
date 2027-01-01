"""Настройки, уведомления, тихие часы, особые дни, дети, статистика, «Что умеет бот»."""
from __future__ import annotations

from datetime import timedelta

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.bot import keyboards as kb
from app.bot.common import NEED_START, keyboard_for, load, load_ctx
from app.bot.handlers.onboarding import FEATURES_TEXT, start_add_child
from app.core.stats import weekly_stats
from app.core.texts import SPECIAL_DAY_LABELS, child_name
from app.core.timeutil import fmt_dur, local_date, mins_to_hhmm
from app.db import session_scope
from app.models import SpecialDay
from app.services.accounts import get_membership, notify_settings, user_children
from app.services.family import referral_link
from app.services.notify import update_pin
from app.services.sleep_service import build_context
from app.services.subscription import active_until, is_premium_child, is_unlimited

router = Router(name="settings")


@router.message(F.text == kb.SETTINGS)
@router.message(Command("settings"))
async def on_settings(message: Message) -> None:
    async with session_scope() as s:
        user, child = await load(s, message.from_user)
        if child is None:
            await message.answer(NEED_START)
            return
        kids = await user_children(s, user.id)
        until = await active_until(s, user.id)
        access = "Доступ бессрочный" if is_unlimited(user.id) else \
            f"Доступ до {until.strftime('%d.%m.%Y')}" if until else "Подписка не оформлена"
        await message.answer(
            f"⚙️ <b>Настройки</b>\nДневник: <b>{child_name(child.name)}</b>\n{access}",
            reply_markup=kb.settings_kb(len(kids) > 1),
        )


@router.message(F.text == kb.FEATURES)
@router.message(Command("help"))
async def on_features(message: Message) -> None:
    await message.answer(FEATURES_TEXT, reply_markup=InlineKeyboardMarkup(
        inline_keyboard=[[kb.webapp_button("📱 Подробнее в приложении", "features")]]))


@router.message(F.text == kb.STATS)
@router.message(Command("stats"))
async def on_stats(message: Message) -> None:
    async with session_scope() as s:
        loaded = await load_ctx(s, message.from_user)
        if loaded is None:
            await message.answer(NEED_START)
            return
        user, ctx = loaded
        if not await is_premium_child(s, ctx.child):
            await message.answer("📊 Статистика доступна по подписке. Базовые отметки и статус остаются бесплатными.",
                                 reply_markup=kb.pay_kb())
            return
        st = weekly_stats(ctx.sleeps, ctx.tz, ctx.now, ctx.norm, days_back=7)
        c = st["cards"]
        lines = [f"📊 <b>Статистика за неделю</b> — {child_name(ctx.child.name)}"]
        if st["complete_days"] == 0:
            lines.append("Пока мало данных: нужна хотя бы одна полная ночь и день.")
        else:
            lines += [
                f"😴 Сон в сутки: {fmt_dur(c['total_sleep']['value'])} "
                f"(ориентир {fmt_dur(c['total_sleep']['norm'][0])}–{fmt_dur(c['total_sleep']['norm'][1])})",
                f"☀️ Бодрствование за день: {fmt_dur(c['awake_day']['value'])}",
                f"⏱ Окно бодрствования: {fmt_dur(c['wake_window']['value'])}",
                f"🧸 Засыпание в среднем: {fmt_dur(c['settle']['value'])}",
            ]
            if st["regime"]["wake"]["avg"] is not None:
                lines.append(f"🌅 Подъём обычно ~{mins_to_hhmm(st['regime']['wake']['avg'])}, "
                             f"отбой ~{mins_to_hhmm(st['regime']['bedtime']['avg'])}")
            lines.append("")
            lines += [f"• {v}" for v in st["conclusions"].values()]
        await message.answer("\n".join(lines), reply_markup=InlineKeyboardMarkup(
            inline_keyboard=[[kb.webapp_button("📈 Все графики", "stats")]]))


@router.message(F.text == kb.PAY)
@router.message(Command("pay"))
async def on_pay(message: Message) -> None:
    await message.answer(await _pay_text(message.from_user), reply_markup=kb.pay_kb())


async def _pay_text(tg_user) -> str:
    async with session_scope() as s:
        user, _ = await load(s, tg_user)
        until = await active_until(s, user.id)
    text = "⭐ <b>Тарифы Дрёмы</b>\nОплата — Telegram Stars, без автосписаний.\n"
    if is_unlimited(tg_user.id):
        text += "У вас бессрочный доступ — платить не нужно.\n"
    elif until:
        text += f"Сейчас доступ до {until.strftime('%d.%m.%Y')}.\n"
    text += ("\nПо подписке: статистика и графики, подсказки «пора укладывать», семья, уход, развитие, PDF.\n"
             "Бесплатно навсегда: отметки сна и живой статус.")
    return text


@router.callback_query(F.data == "pay")
async def cb_pay(cq: CallbackQuery) -> None:
    await cq.answer()
    await cq.message.answer(await _pay_text(cq.from_user), reply_markup=kb.pay_kb())


# ---------- уведомления ----------

@router.callback_query(F.data == "set:notify")
async def cb_notify(cq: CallbackQuery) -> None:
    async with session_scope() as s:
        user, child = await load(s, cq.from_user)
        if child is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        m = await get_membership(s, child.id, user.id)
        await cq.message.answer("🔔 <b>Что присылает бот</b>\nНажмите, чтобы включить или выключить. "
                                "«За N» — за сколько минут предупреждать «пора укладывать».",
                                reply_markup=kb.notify_kb(notify_settings(m), user.notify_all_off))
    await cq.answer()


@router.callback_query(F.data.startswith("ntf:"))
async def cb_notify_change(cq: CallbackQuery) -> None:
    parts = cq.data.split(":")
    async with session_scope() as s:
        user, child = await load(s, cq.from_user)
        if child is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        m = await get_membership(s, child.id, user.id)
        data = notify_settings(m)
        if parts[1] == "t":
            data[parts[2]] = not data.get(parts[2], True)
            if user.notify_all_off and data[parts[2]]:
                user.notify_all_off = False
        elif parts[1] == "lead":
            data["put_down_lead"] = int(parts[2])
        elif parts[1] == "alloff":
            user.notify_all_off = not user.notify_all_off
        m.notify = data
        await cq.message.edit_reply_markup(reply_markup=kb.notify_kb(data, user.notify_all_off))
    await cq.answer("Сохранено")


@router.callback_query(F.data == "set:quiet")
async def cb_quiet(cq: CallbackQuery) -> None:
    async with session_scope() as s:
        user, _ = await load(s, cq.from_user)
        await cq.message.answer("🌙 <b>Тихие часы</b> — в это время подсказки не приходят. "
                                "Ответы на ваши отметки приходят всегда.", reply_markup=kb.quiet_kb(user.quiet_hours))
    await cq.answer()


@router.callback_query(F.data.startswith("quiet:"))
async def cb_quiet_set(cq: CallbackQuery) -> None:
    value = cq.data.split(":")[1]
    async with session_scope() as s:
        user, _ = await load(s, cq.from_user)
        user.quiet_hours = value
    await cq.message.edit_reply_markup(reply_markup=kb.quiet_kb(value))
    await cq.answer("Сохранено")


# ---------- особые дни ----------

@router.callback_query(F.data == "set:special")
async def cb_special(cq: CallbackQuery) -> None:
    await cq.message.answer("🗓 <b>Особый день</b> — когда малыш болеет, режутся зубки, поездка, прививка или скачок. "
                            "Я смягчу ориентиры и подсказки.", reply_markup=kb.special_kb())
    await cq.answer()


@router.callback_query(F.data.startswith("spec:"))
async def cb_special_set(cq: CallbackQuery) -> None:
    _, when, kind = cq.data.split(":")
    if when == "yday" and kind == "menu":
        await cq.message.edit_reply_markup(reply_markup=kb.special_yday_kb())
        await cq.answer()
        return
    async with session_scope() as s:
        loaded = await load_ctx(s, cq.from_user)
        if loaded is None:
            await cq.answer(NEED_START, show_alert=True)
            return
        user, ctx = loaded
        day = local_date(ctx.now, ctx.tz) - (timedelta(days=1) if when == "yday" else timedelta())
        await s.execute(pg_insert(SpecialDay).values(child_id=ctx.child.id, on_date=day, kind=kind)
                        .on_conflict_do_nothing(constraint="uq_special_day"))
    await cq.message.answer(f"Отметила: {SPECIAL_DAY_LABELS[kind]} — {day.strftime('%d.%m')}. "
                            "Ориентиры на сегодня мягче, «сон затянулся» не пришлю.")
    await cq.answer()


# ---------- дети ----------

@router.message(Command("child"))
@router.callback_query(F.data == "child:list")
async def on_child_list(event: Message | CallbackQuery) -> None:
    msg = event.message if isinstance(event, CallbackQuery) else event
    async with session_scope() as s:
        user, child = await load(s, event.from_user)
        kids = await user_children(s, user.id)
    if not kids:
        await msg.answer(NEED_START)
    else:
        rows = [[((("✅ " if c.id == user.active_child_id else "") + child_name(c.name)), f"child:sw:{c.id}")]
                for c, _m in kids]
        rows.append([("➕ Добавить ребёнка", "child:add")])
        await msg.answer("👶 Чей дневник ведём?", reply_markup=kb.ikb(rows))
    if isinstance(event, CallbackQuery):
        await event.answer()


@router.callback_query(F.data.startswith("child:sw:"))
async def cb_child_switch(cq: CallbackQuery) -> None:
    child_id = int(cq.data.split(":")[2])
    async with session_scope() as s:
        user, _ = await load(s, cq.from_user)
        if await get_membership(s, child_id, user.id) is None:
            await cq.answer("Нет доступа к этому дневнику", show_alert=True)
            return
        user.active_child_id = child_id
        from app.models import Child

        child = await s.get(Child, child_id)
        ctx = await build_context(s, child)
        user.keyboard_mode = "night" if ctx.state.night_open else "day"
        await cq.message.answer(f"Теперь ведём дневник: <b>{child_name(child.name)}</b>", reply_markup=keyboard_for(ctx))
        await update_pin(s, user, ctx, force=True)
    await cq.answer()


@router.callback_query(F.data == "child:add")
async def cb_child_add(cq: CallbackQuery, state: FSMContext) -> None:
    await cq.answer()
    await start_add_child(cq.message, state)


@router.callback_query(F.data == "ref:link")
async def cb_ref(cq: CallbackQuery) -> None:
    async with session_scope() as s:
        user, _ = await load(s, cq.from_user)
        link = referral_link(user.referral_code)
    await cq.message.answer(
        "🎁 <b>Пригласите подругу</b>\nКогда она начнёт вести дневник, вам — +3 дня подписки, "
        f"а ей — 7 дней бесплатно.\n\nВаша ссылка:\n{link}", disable_web_page_preview=True)
    await cq.answer()
