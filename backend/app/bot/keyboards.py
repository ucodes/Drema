"""Клавиатуры бота."""
from __future__ import annotations

from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

from app.config import settings
from app.core.hints import LEAD_OPTIONS
from app.core.texts import GOALS, RATING_LABELS, SPECIAL_DAY_LABELS, verb

# Тексты кнопок (все варианты по полу — для фильтров)
def _variants(prefix: str, key: str) -> tuple[str, str, str]:
    return tuple(f"{prefix} {verb(g, key, cap=True)}" for g in ("m", "f", None))  # type: ignore[return-value]


FELL = _variants("😴", "fell")
WOKE = _variants("☀️", "woke")
FELL_AGAIN = _variants("😴", "fell_again")
WOKE_SHORT = tuple(f"👀 {verb(g, 'woke_short', cap=True)} на пару минут" for g in ("m", "f", None))
SETTLE = "🧸 Укладываем"
WHEN = "⏰ Когда укладывать"
STATS = "📊 Статистика"
SETTINGS = "⚙️ Настройки"
FEATURES = "✨ Что умеет бот"
PAY = "⭐ Оплатить"


def _g_idx(gender: str | None) -> int:
    return 0 if gender == "m" else 1 if gender == "f" else 2


def day_keyboard(gender: str | None) -> ReplyKeyboardMarkup:
    i = _g_idx(gender)
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=FELL[i]), KeyboardButton(text=WOKE[i])],
            [KeyboardButton(text=SETTLE), KeyboardButton(text=WHEN)],
            [KeyboardButton(text=STATS), KeyboardButton(text=SETTINGS)],
            [KeyboardButton(text=FEATURES), KeyboardButton(text=PAY)],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Или напишите: «уснул в 14:20»",
    )


def night_keyboard(gender: str | None) -> ReplyKeyboardMarkup:
    i = _g_idx(gender)
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=WOKE[i]), KeyboardButton(text=FELL_AGAIN[i])],
            [KeyboardButton(text=WOKE_SHORT[i])],
            [KeyboardButton(text=STATS), KeyboardButton(text=WHEN)],
            [KeyboardButton(text=SETTINGS), KeyboardButton(text=FEATURES)],
        ],
        resize_keyboard=True,
        is_persistent=True,
        input_field_placeholder="Спокойной ночи 🌙",
    )


def webapp_button(text: str, path: str = "") -> InlineKeyboardButton:
    url = settings.webapp_link(path)
    if settings.webapp_is_https:
        return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=url))
    return InlineKeyboardButton(text=text, url=url) if url.startswith("http") else \
        InlineKeyboardButton(text=text, callback_data="noop")


def ikb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=t, callback_data=d) for t, d in row] for row in rows
    ])


def mark_actions(target: str, obj_id: int, undo_what: str, undo_id: int, extra: list[list[InlineKeyboardButton]] | None = None
                 ) -> InlineKeyboardMarkup:
    """Inline после отметки: «5/10/15/30 мин назад», «Своё время», «Отменить», «Дописать несколько сразу»."""
    rows = [
        [InlineKeyboardButton(text=f"{m} мин назад", callback_data=f"adj:{target}:{obj_id}:{m}") for m in (5, 10, 15, 30)],
        [InlineKeyboardButton(text="🕐 Своё время", callback_data=f"own:{target}:{obj_id}"),
         InlineKeyboardButton(text="↩️ Отменить", callback_data=f"undo:{undo_what}:{undo_id}")],
        [InlineKeyboardButton(text="📝 Дописать несколько сразу", callback_data="bulk")],
    ]
    if extra:
        rows = extra + rows
    return InlineKeyboardMarkup(inline_keyboard=rows)


def fix_button(target: str, obj_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="✏️ Исправить", callback_data=f"fix:{target}:{obj_id}")
    ]])


def cancel_settle(sleep_id: int) -> InlineKeyboardMarkup:
    return ikb([[("↩️ Отменить", f"undo:settle:{sleep_id}")]])


def rating_kb(part: str, on_date: str) -> InlineKeyboardMarkup:
    return ikb([[(label, f"rate:{part}:{on_date}:{key}") for key, label in RATING_LABELS.items()]])


def welcome_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✨ Что умеет бот", callback_data="features")],
        [webapp_button("📱 Посмотреть приложение")],
    ])


def name_kb() -> InlineKeyboardMarkup:
    return ikb([[("Пропустить, без имени", "ob:name:skip")], [("🤰 Я ещё жду малыша", "ob:name:expecting")]])


def gender_kb() -> InlineKeyboardMarkup:
    return ikb([[("👦 Мальчик", "ob:gender:m"), ("👧 Девочка", "ob:gender:f")]])


def goals_kb(selected: list[str]) -> InlineKeyboardMarkup:
    rows = [[(("✅ " if k in selected else "▫️ ") + v, f"ob:goal:{k}")] for k, v in GOALS.items()]
    rows.append([("Готово", "ob:goal:done"), ("Пропустить", "ob:goal:skip")])
    return ikb(rows)


def tz_confirm_kb() -> InlineKeyboardMarkup:
    return ikb([[("Да, верно", "ob:tz:ok"), ("Нет, выбрать вручную", "ob:tz:manual")]])


def utc_offsets_kb() -> InlineKeyboardMarkup:
    offsets = list(range(-12, 15))
    rows, row = [], []
    for h in offsets:
        row.append((f"UTC{'+' if h >= 0 else '−'}{abs(h)}", f"ob:off:{h}"))
        if len(row) == 5:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    return ikb(rows)


BEDTIME_OPTIONS = {
    "16-18": (16 * 60, 18 * 60), "18-20": (18 * 60, 20 * 60), "20-22": (20 * 60, 22 * 60),
    "22-00": (22 * 60, 24 * 60 % 1440), "00-02": (0, 2 * 60),
}
WAKE_OPTIONS = {"4-7": (4 * 60, 7 * 60), "7-9": (7 * 60, 9 * 60), "9-11": (9 * 60, 11 * 60), "11-13": (11 * 60, 13 * 60)}


def bedtime_kb() -> InlineKeyboardMarkup:
    return ikb([
        [("16–18", "ob:bed:16-18"), ("18–20", "ob:bed:18-20"), ("20–22", "ob:bed:20-22")],
        [("22–00", "ob:bed:22-00"), ("00–02", "ob:bed:00-02"), ("Своё", "ob:bed:custom")],
        [("Не знаю, посчитай сам", "ob:bed:auto")],
    ])


def wake_kb() -> InlineKeyboardMarkup:
    return ikb([
        [("4–7", "ob:wake:4-7"), ("7–9", "ob:wake:7-9"), ("9–11", "ob:wake:9-11")],
        [("11–13", "ob:wake:11-13"), ("Своё", "ob:wake:custom")],
    ])


def done_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [webapp_button("📝 Перенести сны", "past"), InlineKeyboardButton(text="⭐ Тарифы и оплата", callback_data="pay")],
        [InlineKeyboardButton(text="👨‍👩‍👧 Позвать семью", callback_data="fam:invite"), webapp_button("📱 Приложение")],
    ])


def settings_kb(has_many_children: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🔔 Что присылает бот", callback_data="set:notify")],
        [InlineKeyboardButton(text="🌙 Тихие часы", callback_data="set:quiet")],
        [InlineKeyboardButton(text="👨‍👩‍👧 Семья", callback_data="fam:menu"),
         InlineKeyboardButton(text="🗓 Особые дни", callback_data="set:special")],
        [InlineKeyboardButton(text="👶 Сменить ребёнка" if has_many_children else "👶 Дети", callback_data="child:list"),
         InlineKeyboardButton(text="➕ Добавить ребёнка", callback_data="child:add")],
        [InlineKeyboardButton(text="🎁 Пригласить подругу", callback_data="ref:link")],
        [webapp_button("⚙️ Все настройки в приложении", "settings")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)


NOTIFY_LABELS = {
    "put_down": "Пора укладывать",
    "forgot": "Не забыли отметить?",
    "settling_long": "Укладываете 25+ минут",
    "long_nap": "Дневной сон затянулся",
    "good_morning": "Доброе утро",
    "no_marks": "Нет отметок",
    "family": "Отметки семьи",
    "morning_summary": "Утренний итог",
    "polls": "Опросы дня и ночи",
}


def notify_kb(notify: dict, all_off: bool) -> InlineKeyboardMarkup:
    rows = []
    for key, label in NOTIFY_LABELS.items():
        on = notify.get(key, True) and not all_off
        rows.append([InlineKeyboardButton(text=("🔔 " if on else "🔕 ") + label, callback_data=f"ntf:t:{key}")])
    lead = int(notify.get("put_down_lead", 15))
    rows.append([InlineKeyboardButton(text=("• " if lead == m else "") + f"за {m}", callback_data=f"ntf:lead:{m}")
                 for m in LEAD_OPTIONS])
    rows.append([InlineKeyboardButton(
        text="🔔 Включить уведомления" if all_off else "🔕 Выключить всё (останутся только ответы на ваши отметки)",
        callback_data="ntf:alloff")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def quiet_kb(current: str) -> InlineKeyboardMarkup:
    opts = [("22–7", "22-7"), ("23–6", "23-6"), ("21–8", "21-8"), ("Писать и ночью", "off")]
    return ikb([[(("✅ " if v == current else "") + t, f"quiet:{v}")] for t, v in opts])


def special_kb() -> InlineKeyboardMarkup:
    rows = [[(label, f"spec:today:{k}")] for k, label in SPECIAL_DAY_LABELS.items()]
    rows.append([("Отметить вчера", "spec:yday:menu")])
    return ikb(rows)


def special_yday_kb() -> InlineKeyboardMarkup:
    return ikb([[(label, f"spec:yday:{k}")] for k, label in SPECIAL_DAY_LABELS.items()])


def pay_kb() -> InlineKeyboardMarkup:
    from app.services.subscription import plans

    p = plans()
    return ikb([
        [(f"⭐ Месяц — {p['month']['stars']} Stars", "buy:month")],
        [(f"⭐ Год — {p['year']['stars']} Stars", "buy:year")],
        [("🎁 +3 дня за подругу", "ref:link")],
    ])
