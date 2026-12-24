"""Подсказки-уведомления и тихие часы. Чистые функции: решают, ЧТО и КОГДА прислать."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.norms import Norm
from app.core.schedule import SleepState, Suggestion
from app.core.timeutil import fmt_dur, fmt_hm, in_range_wrap, local_date, local_minutes, minutes_between

QUIET_PRESETS = {"22-7": (22 * 60, 7 * 60), "23-6": (23 * 60, 6 * 60), "21-8": (21 * 60, 8 * 60)}
LEAD_OPTIONS = (5, 10, 15, 20, 30, 45)
SETTLING_LONG_MIN = 25
NO_MARKS_HOURS = 12


@dataclass
class Hint:
    kind: str
    due_at: datetime
    text: str
    dedupe_key: str


def is_quiet(local_min: int, preset: str) -> bool:
    rng = QUIET_PRESETS.get(preset)
    if rng is None:  # "off" — писать и ночью
        return False
    return in_range_wrap(local_min, rng[0], rng[1])


def _ts(dt: datetime | None) -> int:
    return int(dt.timestamp()) if dt else 0


def compute_hints(*, state: SleepState, suggestion: Suggestion | None, norm: Norm, now: datetime, tzname: str,
                  notify: dict, special_day: bool, child_id: int, user_id: int,
                  wake_range: tuple[int, int], last_mark_at: datetime | None,
                  windows: dict[str, int]) -> list[Hint]:
    """Подсказки, которые пора отправить прямо сейчас (due_at <= now)."""
    out: list[Hint] = []
    prefix = f"{child_id}:{user_id}"
    local_min = local_minutes(now, tzname)
    today = local_date(now, tzname).isoformat()

    # «Пора укладывать» за N минут
    if notify.get("put_down", True) and suggestion is not None and state.status == "awake":
        lead = int(notify.get("put_down_lead", 15))
        due = suggestion.at - timedelta(minutes=lead)
        if due <= now <= suggestion.at + timedelta(minutes=10):
            what = "ночной сон" if suggestion.is_night else "сон"
            mins_left = max(0, int(minutes_between(now, suggestion.at)))
            when = f"через {fmt_dur(mins_left)}" if mins_left > 0 else "уже сейчас"
            out.append(Hint("put_down", due,
                            f"⏰ Пора готовиться: {what} ~в {fmt_hm(suggestion.at, tzname)} ({when}).",
                            f"put:{prefix}:{_ts(suggestion.last_wake)}"))

    # «Укладываете уже 25+ минут»
    if notify.get("settling_long", True) and state.status == "settling" and state.since:
        if minutes_between(state.since, now) >= SETTLING_LONG_MIN:
            out.append(Hint("settling_long", state.since + timedelta(minutes=SETTLING_LONG_MIN),
                            "🧸 Укладываете уже больше 25 минут. Можно сделать паузу: приглушить свет, "
                            "покачать, попробовать снова через 10–15 минут. Если малыш уже спит — нажмите «Уснул».",
                            f"settle:{prefix}:{_ts(state.since)}"))

    # «Не забыли отметить?» — бодрствует слишком долго
    if notify.get("forgot", True) and state.status == "awake" and state.since:
        limit = max(windows.values()) * 1.7
        awake = minutes_between(state.since, now)
        if awake >= limit:
            out.append(Hint("forgot", state.since + timedelta(minutes=limit),
                            f"🤔 Малыш бодрствует уже {fmt_dur(awake)}. Не забыли отметить сон? "
                            "Можно написать, например: «уснул в 14:20».",
                            f"forgot:{prefix}:{_ts(state.since)}"))

    # Дневной сон
    if state.status == "sleeping" and state.current is not None and not state.current.is_night:
        slept = minutes_between(state.since, now)
        if notify.get("long_nap", True) and not special_day and slept >= norm.max_nap:
            out.append(Hint("long_nap", state.since + timedelta(minutes=norm.max_nap),
                            f"😴 Дневной сон затянулся — уже {fmt_dur(slept)}. Чтобы сберечь ночной сон, "
                            "можно мягко разбудить.",
                            f"longnap:{prefix}:{_ts(state.since)}"))
        if notify.get("forgot", True) and slept >= norm.max_nap * 1.6:
            out.append(Hint("forgot", state.since + timedelta(minutes=norm.max_nap * 1.6),
                            "🤔 Малыш спит уже долго. Не забыли отметить пробуждение?",
                            f"forgotwake:{prefix}:{_ts(state.since)}"))

    # «Доброе утро» — ночь не закрыта, а обычный подъём уже прошёл
    if notify.get("good_morning", True) and state.night_open:
        if in_range_wrap(local_min, wake_range[1] + 30, 13 * 60):
            out.append(Hint("good_morning", now,
                            "☀️ Доброе утро! Малыш уже проснулся? Нажмите «Проснулся» — и я подведу итог ночи.",
                            f"morning:{prefix}:{today}"))

    # «Нет отметок»
    if notify.get("no_marks", True) and last_mark_at is not None and not state.night_open:
        if minutes_between(last_mark_at, now) >= NO_MARKS_HOURS * 60 and in_range_wrap(local_min, 10 * 60, 20 * 60):
            out.append(Hint("no_marks", now,
                            "📝 Давно нет отметок. Если забыли — допишите сны текстом, например: «спал с 13 до 14:30».",
                            f"nomarks:{prefix}:{today}"))
    return [h for h in out if h.due_at <= now]
