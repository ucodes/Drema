"""Тексты итогов: итог дня, итог ночи, утреннее сообщение."""
from __future__ import annotations

from datetime import datetime

from app.core.domain import Sleep
from app.core.norms import Norm, disclaimer
from app.core.schedule import Suggestion
from app.core.texts import child_name, verb
from app.core.timeutil import fmt_dur, fmt_hm, minutes_between, plural


def day_summary(naps: list[Sleep], day_wake: datetime | None, bedtime: datetime, now: datetime) -> str:
    done = [n for n in naps if n.end is not None]
    total = sum(n.net_minutes(now) for n in done)
    lines = ["📋 <b>Итог дня</b>"]
    if done:
        lines.append(f"Дневных снов: {len(done)}, суммарно {fmt_dur(total)}")
        longest = max(n.net_minutes(now) for n in done)
        lines.append(f"Самый длинный: {fmt_dur(longest)}")
    else:
        lines.append("Дневных снов не отмечено")
    if day_wake is not None:
        awake = minutes_between(day_wake, bedtime) - sum(n.gross_minutes(now) for n in done)
        lines.append(f"Бодрствование за день: {fmt_dur(awake)}")
    return "\n".join(lines)


def night_summary(night: Sleep, gender: str | None, tzname: str, now: datetime) -> str:
    net = night.net_minutes(now)
    full = [w for w in night.wakings if not w.short]
    short = [w for w in night.wakings if w.short]
    stretches = night.stretches(now)
    lines = [
        "🌙 <b>Итог ночи</b>",
        f"Сон: {fmt_dur(net)} (с {fmt_hm(night.start, tzname)} до {fmt_hm(night.end, tzname)})",
    ]
    if night.wakings:
        parts = []
        if full:
            parts.append(f"{len(full)} {plural(len(full), 'пробуждение', 'пробуждения', 'пробуждений')}")
        if short:
            parts.append(f"{len(short)} {plural(len(short), 'короткое', 'коротких', 'коротких')}")
        lines.append("Ночью: " + ", ".join(parts))
    else:
        lines.append(f"Ни разу не {verb(gender, 'woke_short')} — отличная ночь!")
    if stretches:
        lines.append(f"Самый длинный кусок подряд: {fmt_dur(max(stretches))}")
    return "\n".join(lines)


def morning_message(night: Sleep, yesterday_naps: list[Sleep], name: str | None, gender: str | None,
                    tzname: str, now: datetime, first_nap: Suggestion | None, norm: Norm) -> str:
    parts = [f"☀️ Доброе утро! {child_name(name)} {verb(gender, 'woke')} в {fmt_hm(night.end, tzname)}.", "",
             night_summary(night, gender, tzname, now)]
    done = [n for n in yesterday_naps if n.end is not None]
    if done:
        total_day = sum(n.net_minutes(now) for n in done)
        parts += ["", f"📅 <b>Вчера</b>: {len(done)} {plural(len(done), 'дневной сон', 'дневных сна', 'дневных снов')}, "
                      f"{fmt_dur(total_day)}; всего за сутки {fmt_dur(total_day + night.net_minutes(now))}"]
    if first_nap is not None:
        parts += ["", f"💡 <b>Что попробовать сегодня</b>: первый сон ~в {fmt_hm(first_nap.at, tzname)} "
                      f"(окно {fmt_dur(first_nap.window_min)}). Начните укладывать за 10–15 минут."]
    parts += ["", f"<i>{disclaimer()}</i>"]
    return "\n".join(parts)
