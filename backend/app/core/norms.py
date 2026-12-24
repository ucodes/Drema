"""Нормы сна по возрасту (из norms.yaml) и расчёт (корректированного) возраста."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.timeutil import plural

DAYS_IN_MONTH = 30.4375
WINDOW_TYPES = ("first", "regular", "after_short", "before_night")
_NORMS_PATH = Path(__file__).resolve().parent.parent / "data" / "norms.yaml"


@dataclass(frozen=True)
class Norm:
    from_months: float
    to_months: float
    wake_window: dict[str, tuple[int, int]]
    total_sleep: tuple[int, int]
    night_sleep: tuple[int, int]
    day_sleep: tuple[int, int]
    naps: tuple[int, int]
    awake_day: tuple[int, int]
    max_nap: int
    bedtime: tuple[int, int]
    wake_time: tuple[int, int]

    def ww(self, kind: str) -> tuple[int, int]:
        return self.wake_window.get(kind) or self.wake_window["regular"]

    def ww_mid(self, kind: str) -> int:
        lo, hi = self.ww(kind)
        return (lo + hi) // 2

    @property
    def naps_typical(self) -> int:
        lo, hi = self.naps
        return int(round((lo + hi) / 2))


@lru_cache(maxsize=4)
def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def norms_data(path: Path | None = None) -> dict:
    return _load(str(path or _NORMS_PATH))


def all_norms(path: Path | None = None) -> list[Norm]:
    out = []
    for row in norms_data(path)["ages"]:
        out.append(
            Norm(
                from_months=row["from_months"],
                to_months=row["to_months"],
                wake_window={k: tuple(v) for k, v in row["wake_window"].items()},
                total_sleep=tuple(row["total_sleep"]),
                night_sleep=tuple(row["night_sleep"]),
                day_sleep=tuple(row["day_sleep"]),
                naps=tuple(row["naps"]),
                awake_day=tuple(row["awake_day"]),
                max_nap=row["max_nap"],
                bedtime=tuple(row["bedtime"]),
                wake_time=tuple(row["wake_time"]),
            )
        )
    return out


def disclaimer() -> str:
    return norms_data()["disclaimer"]


def short_nap_minutes() -> int:
    return int(norms_data().get("short_nap_minutes", 45))


def age_days(birth: date | None, today: date) -> int:
    if birth is None:
        return 90  # без даты рождения считаем по 3 месяцам
    return max(0, (today - birth).days)


def corrected_age_days(birth: date | None, due: date | None, today: date) -> int:
    """Корректированный возраст (по ПДР) для недоношенных — до 24 месяцев."""
    real = age_days(birth, today)
    if birth is None or due is None:
        return real
    prematurity = (due - birth).days
    if prematurity >= 14 and real < 730:
        return max(0, real - prematurity)
    return real


def norm_for_age_days(days: int) -> Norm:
    months = days / DAYS_IN_MONTH
    norms = all_norms()
    for n in norms:
        if n.from_months <= months < n.to_months:
            return n
    return norms[-1]


def norm_for(birth: date | None, today: date, due: date | None = None) -> Norm:
    return norm_for_age_days(corrected_age_days(birth, due, today))


def format_age(birth: date | None, today: date) -> str:
    if birth is None:
        return ""
    days = (today - birth).days
    if days < 0:
        return ""
    if days < 14:
        return f"{days} {plural(days, 'день', 'дня', 'дней')}"
    if days < 61:
        w = days // 7
        return f"{w} {plural(w, 'неделя', 'недели', 'недель')}"
    # календарные месяцы
    months = (today.year - birth.year) * 12 + (today.month - birth.month)
    if today.day < birth.day:
        months -= 1
    if months < 12:
        anchor_month = birth.month + months
        anchor = date(birth.year + (anchor_month - 1) // 12, (anchor_month - 1) % 12 + 1, min(birth.day, 28))
        rest = (today - anchor).days
        s = f"{months} мес"
        if rest:
            s += f" {rest} дн"
        return s
    years, m = divmod(months, 12)
    s = f"{years} {plural(years, 'год', 'года', 'лет')}"
    if m:
        s += f" {m} мес"
    return s


def leaps() -> list[dict]:
    return list(norms_data().get("leaps", []))


def leap_status(birth: date | None, due: date | None, today: date) -> dict:
    """Текущий/ближайший скачок по неделям от ПДР (или от рождения)."""
    if birth is None:
        return {"current": None, "next": None, "weeks": None}
    anchor = due or birth
    weeks = (today - anchor).days / 7
    current = None
    nxt = None
    for lp in leaps():
        if lp["week"] - 1 <= weeks <= lp["week"] + 2:
            current = lp
        if lp["week"] - 1 > weeks and nxt is None:
            nxt = lp
    return {"current": current, "next": nxt, "weeks": round(weeks, 1)}
