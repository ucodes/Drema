"""Классификация сна: ночь / дневной сон / вечерний сон."""
from __future__ import annotations

from statistics import median

from app.core.domain import ChildProfile
from app.core.norms import Norm
from app.core.timeutil import circular_mean_minutes, in_range_wrap

LOOKING_DAYS = 3  # режим «присматриваюсь»
NIGHT_BEFORE_BEDTIME = 60
NIGHT_UNTIL_BEFORE_WAKE = 120
MORNING_ZONE_BEFORE_WAKE = 90
MORNING_ZONE_END = 14 * 60


def _hist_range(values: list[int], spread: int) -> tuple[int, int] | None:
    if len(values) < LOOKING_DAYS:
        return None
    center = circular_mean_minutes(values)
    if center is None:
        return None
    return (center - spread) % 1440, (center + spread) % 1440


def bedtime_range(profile: ChildProfile, norm: Norm, history: list[int] | None = None) -> tuple[int, int]:
    """Обычный отбой: из онбординга → по истории → по возрасту."""
    if profile.regime.get("desired_bedtime") is not None:
        b = int(profile.regime["desired_bedtime"])
        return (b - 30) % 1440, (b + 30) % 1440
    if profile.bedtime_from is not None and profile.bedtime_to is not None:
        return profile.bedtime_from, profile.bedtime_to
    hist = _hist_range(history or [], 45)
    return hist or norm.bedtime


def wake_range(profile: ChildProfile, norm: Norm, history: list[int] | None = None) -> tuple[int, int]:
    if profile.regime.get("desired_wake") is not None:
        w = int(profile.regime["desired_wake"])
        return (w - 30) % 1440, (w + 30) % 1440
    if profile.wake_from is not None and profile.wake_to is not None:
        return profile.wake_from, profile.wake_to
    hist = _hist_range(history or [], 45)
    return hist or norm.wake_time


def typical_wake_minutes(profile: ChildProfile, norm: Norm, history: list[int] | None = None) -> int:
    if history and len(history) >= LOOKING_DAYS:
        return int(median(history))
    lo, hi = wake_range(profile, norm, history)
    if hi < lo:
        hi += 1440
    return ((lo + hi) // 2) % 1440


def typical_bedtime_minutes(profile: ChildProfile, norm: Norm, history: list[int] | None = None) -> int:
    if history and len(history) >= LOOKING_DAYS:
        return circular_mean_minutes(history) or norm.bedtime[0]
    lo, hi = bedtime_range(profile, norm, history)
    if hi < lo:
        hi += 1440
    return ((lo + hi) // 2) % 1440


def classify_start(local_min: int, bed: tuple[int, int], wake: tuple[int, int]) -> str:
    """Ночь, если сон начался в [отбой − 60 мин; подъём − 2 ч)."""
    night_from = (bed[0] - NIGHT_BEFORE_BEDTIME) % 1440
    night_to = (wake[0] - NIGHT_UNTIL_BEFORE_WAKE) % 1440
    return "night" if in_range_wrap(local_min, night_from, night_to) else "day"


def is_morning_zone(local_min: int, wake: tuple[int, int]) -> bool:
    start = (wake[0] - MORNING_ZONE_BEFORE_WAKE) % 1440
    return in_range_wrap(local_min, start, MORNING_ZONE_END)


def offer_evening_nap(duration_min: float, end_local_min: int, tracking_days: int) -> bool:
    """Предлагать ли «Это был вечерний сон» после пробуждения из «ночи»."""
    before_late = in_range_wrap(end_local_min, 16 * 60, 23 * 60)
    if not before_late:
        return False
    if tracking_days < LOOKING_DAYS:
        return duration_min < 150
    return duration_min < 90
