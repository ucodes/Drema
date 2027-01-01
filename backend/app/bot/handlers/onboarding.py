"""Онбординг: /start → имя → пол → дата рождения → цели → город → отбой → подъём → «Всё готово»."""
from __future__ import annotations

import re
from datetime import date

from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot import keyboards as kb
from app.bot.common import keyboard_for
from app.bot.instance import get_bot
from app.bot.states import Onboarding
from app.config import settings
from app.core.geo import find_timezone, offset_zone, utc_offset_label
from app.core.norms import disclaimer, format_age, norm_for
from app.core.schedule import first_nap_from_wake
from app.core.texts import child_name
from app.core.timeutil import fmt_dur, local_date, mins_to_hhmm, to_local, utcnow
from app.db import session_scope
from app.services.accounts import create_child, get_active_child, get_or_create_user
from app.services.family import accept_invite
from app.services.notify import update_pin
from app.services.sleep_service import build_context
from app.services.subscription import ensure_trial, register_referral, reward_referral

router = Router(name="onboarding")

# Текст шагов онбординга — только обычные сообщения: команды («/settings») не должны становиться ответом
# на вопрос (имя, город…) и не должны молча проглатываться.
TEXT_ONLY = F.text & ~F.text.startswith("/")

WELCOME = (
    "Привет! Я <b>Дрёма</b> 🌙 — тихая помощница для родителей.\n\n"
    "Вот что я умею:\n"
    "• отмечать сон малыша одной кнопкой «Уснул» / «Проснулся»;\n"
    "• считать окна бодрствования и подсказывать, <b>когда укладывать</b>;\n"
    "• подводить итоги дня и ночи, показывать понятную статистику;\n"
    "• вести дневник вместе с семьёй, отмечать кормления и подгузники.\n\n"
    "🎁 <b>7 дней все функции бесплатно, без автосписаний.</b>\n\n"
    "Продолжая, вы принимаете <a href=\"{terms}\">условия использования</a> и "
    "<a href=\"{privacy}\">политику обработки персональных данных</a>."
)

FEATURES_TEXT = (
    "✨ <b>Что умеет Дрёма</b>\n\n"
    "😴 <b>Сон</b> — кнопки «Уснул», «Проснулся», «Укладываем»; ночной режим с короткими пробуждениями.\n"
    "⏰ <b>Когда укладывать</b> — окно бодрствования по возрасту, а через 3 дня — по ритму вашего малыша.\n"
    "✍️ <b>Задним числом</b> — просто напишите: «уснул в 14:20», «спал с 13 до 14:30».\n"
    "📌 <b>Живой статус</b> в закрепе: сколько спит или бодрствует.\n"
    "🔔 <b>Подсказки</b> — «пора укладывать», «сон затянулся», тихие часы ночью.\n"
    "📊 <b>Статистика</b> — сон по дням, окна, ночь, режим недели, PDF для врача.\n"
    "🍼 <b>Уход</b> — кормления, подгузники, прогулки, купание.\n"
    "👨‍👩‍👧 <b>Семья</b> — общий дневник, отметки видят все.\n"
)


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext) -> None:
    args = (command.args or "").strip()
    tg = message.from_user
    async with session_scope() as s:
        user, created = await get_or_create_user(s, tg.id, tg.first_name or "", tg.username)

        if args.startswith("join_"):
            child, status = await accept_invite(s, args[5:], user)
            if child is None:
                await message.answer(status)
                return
            first_join = not user.onboarding_done
            user.onboarding_done = True
            ctx = await build_context(s, child)
            user.keyboard_mode = "night" if ctx.state.night_open else "day"
            await state.clear()
            await message.answer(
                f"👋 Вы {'уже в' if status == 'already' else 'присоединились к'} дневнику "
                f"<b>{child_name(child.name)}</b>. Отметки видны всей семье, и вы тоже можете отмечать сон.",
                reply_markup=keyboard_for(ctx),
            )
            if first_join:
                await ensure_trial(s, user)
            await update_pin(s, user, ctx, force=True)
            if status == "joined":
                try:
                    await get_bot().send_message(
                        child.created_by_id,
                        f"👨‍👩‍👧 {user.first_name or 'Новый участник'} присоединился(ась) к дневнику "
                        f"{child_name(child.name)}.", disable_notification=True)
                except Exception:  # noqa: BLE001
                    pass
            return

        if args.startswith("ref_") and created:
            await register_referral(s, user, args[4:])

        if user.onboarding_done and await get_active_child(s, user):
            child = await get_active_child(s, user)
            ctx = await build_context(s, child)
            await message.answer("С возвращением! 🌙 Кнопки — внизу.", reply_markup=keyboard_for(ctx))
            await update_pin(s, user, ctx, force=True)
            return

    await state.clear()
    await state.update_data(add_child=False)
    await message.answer(
        WELCOME.format(terms=settings.terms_url, privacy=settings.privacy_url),
        reply_markup=kb.welcome_kb(), disable_web_page_preview=True,
    )
    await ask_name(message, state)


async def ask_name(message: Message, state: FSMContext) -> None:
    await state.set_state(Onboarding.name)
    await message.answer("Как зовут малыша?", reply_markup=kb.name_kb())


@router.callback_query(F.data == "features")
async def cb_features(cq: CallbackQuery) -> None:
    await cq.message.answer(FEATURES_TEXT, reply_markup=kb.InlineKeyboardMarkup(
        inline_keyboard=[[kb.webapp_button("Подробнее в приложении", "features")]]))
    await cq.answer()


@router.message(Onboarding.name, TEXT_ONLY)
async def on_name(message: Message, state: FSMContext) -> None:
    name = message.text.strip()
    if not 1 <= len(name) <= 40:
        await message.answer("Имя должно быть от 1 до 40 символов. Попробуйте ещё раз.")
        return
    await state.update_data(name=name[:1].upper() + name[1:])
    await ask_gender(message, state)


@router.callback_query(Onboarding.name, F.data.startswith("ob:name:"))
async def cb_name(cq: CallbackQuery, state: FSMContext) -> None:
    action = cq.data.split(":")[2]
    await cq.answer()
    if action == "expecting":
        async with session_scope() as s:
            user, _ = await get_or_create_user(s, cq.from_user.id, cq.from_user.first_name or "")
            user.expecting = True
        await state.clear()
        await cq.message.answer(
            "🤰 Как здорово! Режим для ожидания малыша мы ещё готовим — скоро здесь появятся "
            "полезные материалы по неделям.\n\nКогда малыш родится, нажмите /start — и начнём дневник сна.")
        return
    await state.update_data(name=None)
    await ask_gender(cq.message, state)


async def ask_gender(message: Message, state: FSMContext) -> None:
    await state.set_state(Onboarding.gender)
    await message.answer("Мальчик или девочка? Это нужно, чтобы писать «уснул» или «уснула».",
                         reply_markup=kb.gender_kb())


@router.callback_query(Onboarding.gender, F.data.startswith("ob:gender:"))
async def cb_gender(cq: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(gender=cq.data.split(":")[2])
    await cq.answer()
    await state.set_state(Onboarding.birth)
    await cq.message.answer("Когда родился малыш? Напишите дату в формате <b>ДД.ММ.ГГГГ</b>, например 05.09.2026.")


def parse_birth(text: str, today: date) -> date | None:
    m = re.fullmatch(r"\s*(\d{1,2})[./\-\s](\d{1,2})[./\-\s](\d{4})\s*", text)
    if not m:
        return None
    try:
        d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    if d > today or (today - d).days > 6 * 366:
        return None
    return d


@router.message(Onboarding.birth, TEXT_ONLY)
async def on_birth(message: Message, state: FSMContext) -> None:
    d = parse_birth(message.text, date.today())
    if d is None:
        await message.answer("Не получилось распознать дату 🙈 Напишите, пожалуйста, в формате ДД.ММ.ГГГГ — "
                             "например, 05.09.2026. Дата не может быть в будущем.")
        return
    await state.update_data(birth=d.isoformat(), goals=[])
    await state.set_state(Onboarding.goals)
    await message.answer("Что для вас сейчас важнее? Можно выбрать несколько.", reply_markup=kb.goals_kb([]))


@router.callback_query(Onboarding.goals, F.data.startswith("ob:goal:"))
async def cb_goal(cq: CallbackQuery, state: FSMContext) -> None:
    key = cq.data.split(":")[2]
    data = await state.get_data()
    goals: list[str] = list(data.get("goals") or [])
    if key in ("done", "skip"):
        if key == "skip":
            goals = []
        await state.update_data(goals=goals)
        await cq.answer()
        await cq.message.edit_reply_markup(reply_markup=None)
        await state.set_state(Onboarding.city)
        await cq.message.answer("В каком городе вы живёте? Так я буду правильно считать время.")
        return
    if key in goals:
        goals.remove(key)
    else:
        goals.append(key)
    await state.update_data(goals=goals)
    await cq.message.edit_reply_markup(reply_markup=kb.goals_kb(goals))
    await cq.answer()


@router.message(Onboarding.city, TEXT_ONLY)
async def on_city(message: Message, state: FSMContext) -> None:
    city = message.text.strip()[:100]
    zone = find_timezone(city)
    if zone is None:
        await state.update_data(city=city)
        await message.answer("Не нашла такой город в справочнике. Выберите разницу с UTC "
                             "(для Москвы это UTC+3):", reply_markup=kb.utc_offsets_kb())
        return
    await state.update_data(city=city, tz=zone)
    now_local = to_local(utcnow(), zone).strftime("%H:%M")
    await message.answer(f"Часовой пояс: <b>{zone}</b> ({utc_offset_label(zone)}), сейчас там {now_local}. Верно?",
                         reply_markup=kb.tz_confirm_kb())


@router.callback_query(Onboarding.city, F.data.startswith("ob:tz:"))
async def cb_tz(cq: CallbackQuery, state: FSMContext) -> None:
    await cq.answer()
    if cq.data.endswith("manual"):
        await cq.message.answer("Выберите разницу с UTC:", reply_markup=kb.utc_offsets_kb())
        return
    await ask_bedtime(cq.message, state)


@router.callback_query(Onboarding.city, F.data.startswith("ob:off:"))
async def cb_offset(cq: CallbackQuery, state: FSMContext) -> None:
    hours = int(cq.data.split(":")[2])
    await state.update_data(tz=offset_zone(hours))
    await cq.answer()
    await ask_bedtime(cq.message, state)


async def ask_bedtime(message: Message, state: FSMContext) -> None:
    await state.set_state(Onboarding.bedtime)
    await message.answer("Во сколько малыш обычно засыпает на ночь?", reply_markup=kb.bedtime_kb())


def parse_hhmm(text: str) -> int | None:
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.\s](\d{2}))?\s*", text)
    if not m:
        return None
    h, mm = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mm > 59:
        return None
    return h * 60 + mm


@router.callback_query(Onboarding.bedtime, F.data.startswith("ob:bed:"))
async def cb_bed(cq: CallbackQuery, state: FSMContext) -> None:
    key = cq.data.split(":")[2]
    await cq.answer()
    if key == "custom":
        await state.set_state(Onboarding.bedtime_custom)
        await cq.message.answer("Напишите время обычного отбоя, например 20:30.")
        return
    if key == "auto":
        await state.update_data(bed=None)
    else:
        await state.update_data(bed=list(kb.BEDTIME_OPTIONS[key]))
    await ask_wake(cq.message, state)


@router.message(Onboarding.bedtime_custom, TEXT_ONLY)
async def on_bed_custom(message: Message, state: FSMContext) -> None:
    m = parse_hhmm(message.text)
    if m is None:
        await message.answer("Напишите время в формате ЧЧ:ММ, например 20:30.")
        return
    await state.update_data(bed=[(m - 30) % 1440, (m + 30) % 1440])
    await ask_wake(message, state)


async def ask_wake(message: Message, state: FSMContext) -> None:
    await state.set_state(Onboarding.wake)
    await message.answer("А во сколько обычно просыпается утром?", reply_markup=kb.wake_kb())


@router.callback_query(Onboarding.wake, F.data.startswith("ob:wake:"))
async def cb_wake(cq: CallbackQuery, state: FSMContext) -> None:
    key = cq.data.split(":")[2]
    await cq.answer()
    if key == "custom":
        await state.set_state(Onboarding.wake_custom)
        await cq.message.answer("Напишите время обычного подъёма, например 7:30.")
        return
    await state.update_data(wake=list(kb.WAKE_OPTIONS[key]))
    await finish(cq.message, cq.from_user, state)


@router.message(Onboarding.wake_custom, TEXT_ONLY)
async def on_wake_custom(message: Message, state: FSMContext) -> None:
    m = parse_hhmm(message.text)
    if m is None:
        await message.answer("Напишите время в формате ЧЧ:ММ, например 7:30.")
        return
    await state.update_data(wake=[(m - 30) % 1440, (m + 30) % 1440])
    await finish(message, message.from_user, state)


async def finish(message: Message, tg_user, state: FSMContext) -> None:
    data = await state.get_data()
    await state.clear()
    birth = date.fromisoformat(data["birth"]) if data.get("birth") else None
    bed = tuple(data["bed"]) if data.get("bed") else None
    wake = tuple(data["wake"]) if data.get("wake") else None
    zone = data.get("tz") or "Europe/Moscow"
    add_child = bool(data.get("add_child"))

    async with session_scope() as s:
        user, _ = await get_or_create_user(s, tg_user.id, tg_user.first_name or "", tg_user.username)
        child = await create_child(s, user, name=data.get("name"), gender=data.get("gender"), birth_date=birth,
                                   timezone=zone, city=data.get("city"), goals=data.get("goals") or [],
                                   bedtime=bed, wake=wake)
        first_time = not user.onboarding_done
        user.onboarding_done = True
        if first_time:
            await ensure_trial(s, user)
            referrer_id = await reward_referral(s, user)
            if referrer_id:
                try:
                    await get_bot().send_message(
                        referrer_id, f"🎁 Ваша подруга начала вести дневник — дарим +{settings.referral_bonus_days} дня "
                                     "подписки!", disable_notification=True)
                except Exception:  # noqa: BLE001
                    pass

        today = local_date(utcnow(), zone)
        norm = norm_for(birth, today)
        wake_mid = ((wake[0] + (wake[1] if wake[1] >= wake[0] else wake[1] + 1440)) // 2) % 1440 if wake \
            else (norm.wake_time[0] + norm.wake_time[1]) // 2
        ww, first_nap = first_nap_from_wake(wake_mid, norm)
        lo, hi = norm.ww("regular")
        age = format_age(birth, today)
        nm = child_name(data.get("name"))
        text = (
            f"🎉 <b>Всё готово!</b>\n\n"
            f"{nm}{', ' + age if age else ''}.\n"
            f"Ориентир окна бодрствования в этом возрасте — <b>{fmt_dur(lo)}–{fmt_dur(hi)}</b>, "
            f"первое окно дня обычно короче: ~{fmt_dur(ww)}.\n"
            f"Если подъём около {mins_to_hhmm(wake_mid)}, первый дневной сон — примерно в <b>{mins_to_hhmm(first_nap)}</b>.\n"
            f"Через 3 дня отметок я подстрою окна под ритм {nm if data.get('name') else 'малыша'}.\n\n"
            f"<i>{disclaimer()}</i>\n\n"
            f"Если вы уже вели записи — перенесите прошлые дни: напишите, например, «вчера спал с 13 до 14:30», "
            f"или откройте приложение."
        )
        await message.answer(text, reply_markup=kb.done_kb())

        ctx = await build_context(s, child)
        user.keyboard_mode = "day"
        if add_child:
            await message.answer(f"👶 Дневник {nm} создан и выбран. Переключаться между детьми — /child.",
                                 reply_markup=keyboard_for(ctx))
            await update_pin(s, user, ctx, force=True)
        else:
            # закреп без reply-клавиатуры, чтобы его можно было редактировать живым статусом
            pin = await message.answer("📌 Нажмите «Уснул» или «Проснулся» — и я начну считать.")
            await message.answer("Кнопки — внизу 👇", reply_markup=keyboard_for(ctx))
            try:
                await get_bot().pin_chat_message(message.chat.id, pin.message_id, disable_notification=True)
                user.pinned_message_id = pin.message_id
                user.pinned_text = pin.text
            except Exception:  # noqa: BLE001
                pass


async def start_add_child(message: Message, state: FSMContext) -> None:
    """Добавление ещё одного ребёнка — тот же сценарий без приветствия."""
    await state.clear()
    await state.update_data(add_child=True)
    await ask_name(message, state)


@router.message(StateFilter(Onboarding), F.text.startswith("/"), ~Command("help", "paysupport"))
async def on_command_during_onboarding(message: Message) -> None:
    """Команда посреди онбординга (кроме /start, /help и /paysupport): объясняем, а не молчим."""
    await message.answer("Давайте сначала закончим знакомство — ответьте на вопрос выше 🙂\n"
                         "Чтобы начать заново, отправьте /start.")
