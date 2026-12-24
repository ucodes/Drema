"""Генератор правдоподобных данных для демо-ребёнка «Developer Kid» (мальчик, 3 месяца).

Профиль (реальный 3-месячный малыш):
- сон в сутки 15,6–17,1 ч, ночь 11,9–12,9 ч, днём 3,7–4,4 ч; 3–4 дневных сна;
- окна: первое 1:18–1:31, дневные 1:15–1:40, перед ночью 1:47–2:13;
- бодрствование за день 6:20–8:07; подъём 08:35–10:10; отбой 20:01–21:03;
- засыпание 4–9 мин; ночных пробуждений 0–1, самый длинный кусок ночью 7:53–12:56;
- длина суток 23:25–23:56 (выдерживается для последних 7 суток — см. DECISIONS.md).

Генератор детерминирован (seed) и не зависит от БД: тесты проверяют по нему расчёты статистики.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from app.core.domain import Sleep, Waking
from app.core.timeutil import local_date, local_dt

# Диапазоны профиля (минуты)
PROFILE = {
    "total_sleep": (936, 1026),
    "night_sleep": (714, 774),
    "day_sleep": (222, 264),
    "naps": (3, 4),
    "ww_first": (78, 91),
    "ww_day": (75, 100),
    "ww_before_night": (107, 133),
    "awake_day": (380, 487),
    "wake_time": (515, 610),
    "bedtime": (1201, 1263),
    "settle": (4, 9),
    "night_wakings": (0, 1),
    "longest_stretch": (473, 776),
    "day_length": (1405, 1436),
}
AGE_DAYS = 95
WAKE_TYPICAL = 552  # 09:12


@dataclass
class DemoData:
    birth: date
    sleeps: list[Sleep] = field(default_factory=list)
    care: list[dict] = field(default_factory=list)
    growth: list[dict] = field(default_factory=list)
    notes: list[dict] = field(default_factory=list)
    special: list[dict] = field(default_factory=list)


def _clamp(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))


def _split_naps(rng: random.Random, S: int) -> tuple[list[int], list[int]]:
    """Окна и длительности дневных снов так, чтобы день длиной S минут попал в профиль."""
    d_lo, d_hi = 224, 262
    a_lo, a_hi = 385, 485
    for _ in range(20000):
        n = 4 if rng.random() < 0.55 else 3
        windows = [rng.randint(*PROFILE["ww_first"])]
        windows += [rng.randint(*PROFILE["ww_day"]) for _ in range(n - 1)]
        windows.append(rng.randint(*PROFILE["ww_before_night"]))
        W = sum(windows)
        D = S - W
        if d_lo <= D <= d_hi and a_lo <= W <= a_hi:
            break
    else:  # детерминированный запасной вариант
        W = _clamp(S - 243, a_lo, a_hi)
        n = 3 if W <= 424 else 4
        first, before = 91, 133
        mid = _clamp((W - first - before) // (n - 1), 75, 100)
        windows = [first] + [mid] * (n - 1) + [before]
        windows[-1] += W - sum(windows)
        D = S - sum(windows)
    weights = [rng.uniform(0.8, 1.6) for _ in range(n)]
    weights[-1] = 0.6
    base = 33
    rest = D - base * n
    naps = [base + int(rest * w / sum(weights)) for w in weights]
    naps[0] += D - sum(naps)
    return windows, naps


def generate(now: datetime, tzname: str = "Europe/Moscow", days: int = 30, seed: int = 42) -> DemoData:
    rng = random.Random(seed)
    today = local_date(now, tzname)
    data = DemoData(birth=today - timedelta(days=AGE_DAYS))

    def L(day_off: int, minutes: int) -> datetime:
        return local_dt(today + timedelta(days=day_off), minutes, tzname)

    wake = WAKE_TYPICAL
    for off in range(-days, 1):
        # следующий подъём
        if off == -7:
            nxt = rng.randint(584, 592)
        elif off >= -6:
            nxt = max(PROFILE["wake_time"][0], wake - rng.randint(4, 11))
        else:
            nxt = _clamp(wake + rng.randint(-25, 25) + int((WAKE_TYPICAL - wake) * 0.3), *PROFILE["wake_time"])
        # отбой — так, чтобы и день, и ночь попали в профиль
        lo = max(PROFILE["bedtime"][0], nxt + 616, wake + 620)
        hi = min(PROFILE["bedtime"][1] - 1, nxt + 726, wake + 735)
        bed = _clamp(wake + rng.randint(640, 712), lo, hi)
        S = bed - wake
        gross = nxt + 1440 - bed

        windows, naps = _split_naps(rng, S)
        D = sum(naps)
        t = wake
        for i, nap_len in enumerate(naps):
            t += windows[i]
            settle = rng.randint(*PROFILE["settle"])
            data.sleeps.append(Sleep(start=L(off, t), end=L(off, t + nap_len), kind="day",
                                     settle_start=L(off, t - settle)))
            t += nap_len
        t += windows[-1]
        assert t == bed, (t, bed)

        # ночь
        upper = min(PROFILE["night_sleep"][1], PROFILE["total_sleep"][1] - D)
        lower = max(PROFILE["night_sleep"][0], PROFILE["total_sleep"][0] - D)
        if gross <= upper and rng.random() < 0.6:
            net = gross
        else:
            net = rng.randint(max(lower, gross - 60), min(upper, gross))
        wake_dur = gross - net
        wakings: list[Waking] = []
        if wake_dur > 0:
            latest = gross - 480 - wake_dur
            if latest >= 90:
                w_start = rng.randint(90, latest)
            else:
                w_start = rng.randint(480, max(480, gross - wake_dur - 60))
            wakings.append(Waking(start=L(off, bed + w_start), end=L(off, bed + w_start + wake_dur),
                                  short=wake_dur <= 5))
        settle = rng.randint(*PROFILE["settle"])
        data.sleeps.append(Sleep(start=L(off, bed), end=L(off, bed + gross), kind="night",
                                 settle_start=L(off, bed - settle), wakings=wakings))

        # уход: кормления, подгузники, прогулка, купание
        feed_t = wake + 5
        side = "breast_left"
        while feed_t < bed:
            dur = rng.randint(10, 20)
            data.care.append({"type": side, "start": L(off, feed_t), "end": L(off, feed_t + dur)})
            side = "breast_right" if side == "breast_left" else "breast_left"
            feed_t += rng.randint(150, 200)
        for night_feed in (bed + rng.randint(200, 260), bed + rng.randint(420, 520)):
            data.care.append({"type": side, "start": L(off, night_feed), "end": L(off, night_feed + 12)})
        for k in range(rng.randint(6, 8)):
            kind = "diaper_dirty" if k in (1, 4) else "diaper_wet"
            data.care.append({"type": kind, "start": L(off, wake + 10 + k * 90 + rng.randint(0, 30)), "end": None})
        walk_start = wake + windows[0] + windows[1] + naps[0] - 10
        data.care.append({"type": "walk", "start": L(off, walk_start), "end": L(off, walk_start + rng.randint(60, 95))})
        data.care.append({"type": "bath", "start": L(off, bed - 40), "end": L(off, bed - 25)})

        wake = nxt

    # обрезаем по «сейчас»: открытые записи и будущее
    kept: list[Sleep] = []
    for s in data.sleeps:
        if s.settle_start and s.settle_start > now:
            continue
        if s.start > now:
            continue  # укладывание началось, но ещё не уснул — не показываем
        if s.end and s.end > now:
            s.end = None
            s.wakings = [w for w in s.wakings if w.start <= now]
            for w in s.wakings:
                if w.end and w.end > now:
                    w.end = None
        kept.append(s)
    data.sleeps = kept
    data.care = [c for c in data.care if c["start"] <= now]
    for c in data.care:
        if c["end"] and c["end"] > now:
            c["end"] = None

    b = data.birth
    data.growth = [
        {"measured_on": b, "height_cm": 51.0, "weight_kg": 3.42, "head_cm": 34.5},
        {"measured_on": b + timedelta(days=31), "height_cm": 54.6, "weight_kg": 4.35, "head_cm": 37.0},
        {"measured_on": b + timedelta(days=62), "height_cm": 58.1, "weight_kg": 5.30, "head_cm": 39.0},
        {"measured_on": b + timedelta(days=92), "height_cm": 61.2, "weight_kg": 6.10, "head_cm": 40.4},
    ]
    data.notes = [
        {"on_date": b + timedelta(days=42), "kind": "milestone", "text": "Первая осознанная улыбка 😊"},
        {"on_date": b + timedelta(days=75), "kind": "milestone", "text": "Уверенно держит голову на животике"},
        {"on_date": today - timedelta(days=5), "kind": "note", "text": "Впервые долго гулили с папой — целых 10 минут!"},
    ]
    data.special = [{"on_date": today - timedelta(days=10), "kind": "vaccine", "note": "Плановая прививка"}]
    return data
