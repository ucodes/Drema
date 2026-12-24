"""Текущее состояние, личные окна и «Когда укладывать»."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from statistics import median

from app.core.domain import ChildProfile, Sleep
from app.core.norms import WINDOW_TYPES, Norm, short_nap_minutes
from app.core.stats import DayStats
from app.core.timeutil import local_date, local_dt, local_minutes, minutes_between

PERSONAL_MIN_DAYS = 3
PERSONAL_LOOKBACK = 7
CLAMP = 0.15
SPECIAL_DAY_FACTOR = 0.9


@dataclass
class SleepState:
    status: str  # sleeping | night_waking | settling | awake | unknown
    current: Sleep | None = None
    since: datetime | None = None
    last_wake: datetime | None = None
    day_wake: datetime | None = None
    naps_today: list[Sleep] = field(default_factory=list)
    last_sleep: Sleep | None = None

    @property
    def night_open(self) -> bool:
        return self.current is not None and self.current.is_night and self.current.end is None

    @property
    def is_sleeping(self) -> bool:
        return self.status == "sleeping"


@dataclass
class Suggestion:
    at: datetime
    window_min: int
    window_type: str
    is_night: bool
    based_on: str  # norm | personal
    last_wake: datetime


def current_state(sleeps: list[Sleep], now: datetime) -> SleepState:
    started = sorted([s for s in sleeps if s.start is not None], key=lambda s: s.start)
    settling = [s for s in sleeps if s.is_settling]
    open_sleep = next((s for s in reversed(started) if s.end is None), None)

    nights_done = [s for s in started if s.is_night and s.end is not None and s.end <= now]
    day_wake = None
    if nights_done and minutes_between(nights_done[-1].end, now) < 20 * 60:
        day_wake = nights_done[-1].end
    naps_today = [s for s in started if not s.is_night and day_wake and s.start >= day_wake]

    finished = [s for s in started if s.end is not None]
    last_sleep = finished[-1] if finished else None

    if open_sleep is not None:
        w = open_sleep.open_waking()
        if open_sleep.is_night and w is not None:
            return SleepState("night_waking", open_sleep, w.start, w.start, day_wake, naps_today, last_sleep)
        return SleepState("sleeping", open_sleep, open_sleep.start, last_sleep.end if last_sleep else None,
                          day_wake, naps_today, last_sleep)
    if settling:
        s = max(settling, key=lambda x: x.settle_start)
        return SleepState("settling", s, s.settle_start, last_sleep.end if last_sleep else None,
                          day_wake, naps_today, last_sleep)
    if last_sleep is not None:
        return SleepState("awake", None, last_sleep.end, last_sleep.end, day_wake, naps_today, last_sleep)
    return SleepState("unknown")


def personal_windows(days: list[DayStats], norm: Norm) -> dict[str, int] | None:
    """Медиана окон за 7 дней по типам, в коридоре нормы ±15%. None — если данных < 3 дней."""
    complete = [d for d in days if d.complete][-PERSONAL_LOOKBACK:]
    if len(complete) < PERSONAL_MIN_DAYS:
        return None
    out: dict[str, int] = {}
    for kind in WINDOW_TYPES:
        vals = [w.minutes for d in complete for w in d.windows if w.type == kind]
        lo, hi = norm.ww(kind)
        if len(vals) >= 3:
            m = median(vals)
            m = max(lo * (1 - CLAMP), min(hi * (1 + CLAMP), m))
            out[kind] = int(round(m))
        else:
            out[kind] = norm.ww_mid(kind)
    if "after_short" not in out:
        out["after_short"] = int(out["regular"] * 0.85)
    return out


def effective_windows(norm: Norm, personal: dict[str, int] | None, special_day: bool = False) -> dict[str, int]:
    base = dict(personal) if personal else {k: norm.ww_mid(k) for k in WINDOW_TYPES}
    if special_day:
        base = {k: int(round(v * SPECIAL_DAY_FACTOR)) for k, v in base.items()}
    return base


def _next_occurrence(after: datetime, minute_of_day: int, tzname: str) -> datetime:
    d = local_date(after, tzname)
    cand = local_dt(d, minute_of_day, tzname)
    if cand <= after:
        cand = local_dt(d, minute_of_day + 1440, tzname)
    return cand


def typical_nap_minutes(days: list[DayStats]) -> int:
    naps = [n.net_minutes() for d in days[-PERSONAL_LOOKBACK:] for n in d.naps if n.end is not None]
    return int(median(naps)) if len(naps) >= 3 else 60


def next_sleep(state: SleepState, profile: ChildProfile, norm: Norm, windows: dict[str, int],
               bed: tuple[int, int], now: datetime, based_on: str = "norm", nap_len: int = 60) -> Suggestion | None:
    """Когда укладывать в следующий раз."""
    if state.status in ("sleeping", "night_waking", "unknown") or state.last_wake is None:
        return None
    last_wake = state.last_wake
    tzname = profile.tz
    done_naps = [n for n in state.naps_today if n.end is not None]
    target_naps = int(profile.regime.get("naps") or norm.naps_typical)

    if state.day_wake is None or not done_naps:
        kind = "first" if state.day_wake is not None else "regular"
    elif done_naps[-1].net_minutes() < short_nap_minutes():
        kind = "after_short"
    else:
        kind = "regular"

    # ближайший отбой (если уже прошёл недавно — он, тогда сразу «перед ночью»)
    bedtime_dt = _next_occurrence(last_wake - timedelta(hours=6), bed[0], tzname)
    candidate = last_wake + timedelta(minutes=windows[kind])
    projected_after_nap = candidate + timedelta(minutes=nap_len + windows["before_night"] * 0.6)
    is_night = len(done_naps) >= target_naps or projected_after_nap > bedtime_dt + timedelta(minutes=30)
    if is_night:
        kind = "before_night"
        at = last_wake + timedelta(minutes=windows["before_night"])
        earliest = bedtime_dt - timedelta(minutes=60)
        if at < earliest and len(done_naps) >= target_naps:
            at = earliest
        if profile.regime.get("strict") and profile.regime.get("desired_bedtime") is not None:
            at = _next_occurrence(last_wake, int(profile.regime["desired_bedtime"]), tzname)
    else:
        at = candidate
    window = int(round(minutes_between(last_wake, at)))
    return Suggestion(at=at, window_min=window, window_type=kind, is_night=is_night, based_on=based_on,
                      last_wake=last_wake)


def plan_day(state: SleepState, profile: ChildProfile, norm: Norm, windows: dict[str, int],
             bed: tuple[int, int], now: datetime, nap_len: int = 60) -> list[dict]:
    """«Личное окно — как меняется за день»: план окон на сегодня с фактом и прогнозом."""
    tzname = profile.tz
    out: list[dict] = []
    if state.day_wake is None:
        return out
    target_naps = int(profile.regime.get("naps") or norm.naps_typical)
    cursor = state.day_wake
    for i, nap in enumerate(state.naps_today):
        kind = "first" if i == 0 else ("after_short" if state.naps_today[i - 1].net_minutes(now) < short_nap_minutes()
                                       else "regular")
        out.append({"type": kind, "planned": windows[kind], "start": local_minutes(cursor, tzname),
                    "actual": round(minutes_between(cursor, nap.start)), "done": True})
        if nap.end is None:
            return out
        cursor = nap.end
    bedtime_dt = _next_occurrence(state.day_wake, bed[0], tzname)
    n = len(state.naps_today)
    while n < target_naps + 1 and len(out) < 8:
        kind = "first" if n == 0 else "regular"
        if n >= target_naps:
            kind = "before_night"
        planned = windows[kind]
        nap_at = cursor + timedelta(minutes=planned)
        if kind != "before_night" and nap_at + timedelta(minutes=nap_len + windows["before_night"] * 0.6) > \
                bedtime_dt + timedelta(minutes=30):
            kind = "before_night"
            planned = windows[kind]
            nap_at = cursor + timedelta(minutes=planned)
        out.append({"type": kind, "planned": planned, "start": local_minutes(cursor, tzname),
                    "sleep_at": local_minutes(nap_at, tzname), "done": False})
        if kind == "before_night":
            break
        cursor = nap_at + timedelta(minutes=nap_len)
        n += 1
    return out


def expected_awake_day(days: list[DayStats], norm: Norm) -> int:
    vals = [d.awake_min for d in days if d.complete][-PERSONAL_LOOKBACK:]
    if len(vals) >= PERSONAL_MIN_DAYS:
        return int(median(vals))
    return (norm.awake_day[0] + norm.awake_day[1]) // 2


def first_nap_from_wake(wake_minutes: int, norm: Norm) -> tuple[int, int]:
    """Онбординг: (окно, время первого сна в минутах суток) от типичного подъёма."""
    w = norm.ww_mid("first")
    return w, (wake_minutes + w) % 1440
