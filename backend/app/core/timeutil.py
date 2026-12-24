"""Работа со временем и форматирование длительностей по-русски."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

UTC = timezone.utc


def utcnow() -> datetime:
    return datetime.now(UTC)


@lru_cache(maxsize=256)
def tz(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except Exception:  # noqa: BLE001 — неизвестная зона → Москва
        return ZoneInfo("Europe/Moscow")


def to_local(dt: datetime, tzname: str) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(tz(tzname))


def local_minutes(dt: datetime, tzname: str) -> int:
    loc = to_local(dt, tzname)
    return loc.hour * 60 + loc.minute


def local_date(dt: datetime, tzname: str) -> date:
    return to_local(dt, tzname).date()


def local_dt(d: date, minutes: int, tzname: str) -> datetime:
    """Локальная дата + минуты от полуночи → aware datetime в UTC."""
    extra_days, m = divmod(minutes, 1440)
    loc = datetime.combine(d + timedelta(days=extra_days), time(m // 60, m % 60), tzinfo=tz(tzname))
    return loc.astimezone(UTC)


def fmt_hm(dt: datetime | None, tzname: str) -> str:
    if dt is None:
        return "—"
    return to_local(dt, tzname).strftime("%H:%M")


def mins_to_hhmm(m: int | float | None) -> str:
    if m is None:
        return "—"
    m = int(round(m)) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def minutes_between(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 60.0


def fmt_dur(minutes: float | int | None, short: bool = False) -> str:
    """1 ч 39 мин / 40 мин / 2 ч. short=True → 1:39."""
    if minutes is None:
        return "—"
    total = int(round(minutes))
    if total < 0:
        total = 0
    h, m = divmod(total, 60)
    if short:
        return f"{h}:{m:02d}"
    if h and m:
        return f"{h} ч {m} мин"
    if h:
        return f"{h} ч"
    return f"{m} мин"


def in_range_wrap(m: int, start: int, end: int) -> bool:
    """Минута m в интервале [start, end), интервал может переходить через полночь."""
    m %= 1440
    start %= 1440
    end %= 1440
    if start <= end:
        return start <= m < end
    return m >= start or m < end


def circular_mean_minutes(values: list[int]) -> int | None:
    """Среднее время суток с учётом перехода через полночь (для отбоя около 00:00)."""
    if not values:
        return None
    import math

    angles = [v / 1440 * 2 * math.pi for v in values]
    s = sum(math.sin(a) for a in angles)
    c = sum(math.cos(a) for a in angles)
    ang = math.atan2(s, c)
    if ang < 0:
        ang += 2 * math.pi
    return int(round(ang / (2 * math.pi) * 1440)) % 1440


def plural(n: int, one: str, few: str, many: str) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many
