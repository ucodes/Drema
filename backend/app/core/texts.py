"""Тексты с учётом пола малыша и статусные строки."""
from __future__ import annotations

from datetime import datetime

from app.core.timeutil import fmt_dur, fmt_hm, minutes_between

VERBS = {
    "fell": ("уснул", "уснула", "уснул(а)"),
    "woke": ("проснулся", "проснулась", "проснулся(ась)"),
    "fell_again": ("снова уснул", "снова уснула", "снова уснул(а)"),
    "woke_short": ("просыпался", "просыпалась", "просыпался(ась)"),
    "slept": ("спал", "спала", "спал(а)"),
    "was_awake": ("бодрствовал", "бодрствовала", "бодрствовал(а)"),
    "sleeps": ("спит", "спит", "спит"),
}

GOALS = {
    "when": "Понять, когда укладывать",
    "night": "Меньше ночных пробуждений",
    "naps": "Длинные дневные сны",
    "easier": "Укладывать легче",
    "regime": "Выстроить режим",
    "diary": "Просто вести дневник",
    "other": "Другое",
}

SPECIAL_DAY_LABELS = {
    "sick": "🤒 Болеет",
    "teeth": "🦷 Зубки",
    "trip": "🧳 Поездка",
    "vaccine": "💉 Прививка",
    "leap": "🌱 Скачок",
}

RATING_LABELS = {"calm": "😌 Спокойно", "medium": "😐 Средне", "hard": "😣 Тяжело"}


def verb(gender: str | None, key: str, cap: bool = False) -> str:
    m, f, n = VERBS[key]
    s = m if gender == "m" else f if gender == "f" else n
    return s[:1].upper() + s[1:] if cap else s


def child_name(name: str | None) -> str:
    return name or "Малыш"


def status_line(name: str | None, gender: str | None, state, suggestion, now: datetime, tzname: str) -> str:
    """Живой статус для закрепа и шапки Mini App."""
    nm = child_name(name)
    if state.status == "sleeping":
        mins = minutes_between(state.since, now)
        return f"🌙 {nm} спит уже {fmt_dur(mins)} с {fmt_hm(state.since, tzname)}"
    if state.status == "night_waking":
        mins = minutes_between(state.since, now)
        return f"🌗 {nm} {verb(gender, 'woke')} ночью в {fmt_hm(state.since, tzname)} — уже {fmt_dur(mins)}"
    if state.status == "settling":
        mins = minutes_between(state.since, now)
        return f"🧸 Укладываем уже {fmt_dur(mins)} (с {fmt_hm(state.since, tzname)})"
    if state.status == "awake":
        mins = minutes_between(state.since, now)
        s = f"☀️ {nm} бодрствует {fmt_dur(mins)}"
        if suggestion is not None:
            s += f", {'на ночь' if suggestion.is_night else 'укладывать'} ~в {fmt_hm(suggestion.at, tzname)}"
        return s
    return "Нажмите «Уснул» или «Проснулся» — и я начну считать"
