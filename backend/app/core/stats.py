"""Статистика сна: «сутки малыша», окна бодрствования, недельные выводы.

«Сутки малыша» — от утреннего подъёма до следующего утреннего подъёма. Ключ — дата подъёма.
Ночной сон относится к дню, вечером которого начался.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import mean, median

from app.core.domain import Sleep
from app.core.norms import Norm, short_nap_minutes
from app.core.timeutil import (
    circular_mean_minutes,
    fmt_dur,
    local_date,
    local_dt,
    local_minutes,
    minutes_between,
    to_local,
)


@dataclass
class Window:
    start: datetime
    end: datetime
    minutes: float
    type: str  # first | regular | after_short | before_night
    settle_after: float | None = None  # сколько укладывали после окна


@dataclass
class DayStats:
    date: date
    wake_at: datetime
    bedtime: datetime | None = None
    next_wake: datetime | None = None
    naps: list[Sleep] = field(default_factory=list)
    night: Sleep | None = None
    windows: list[Window] = field(default_factory=list)
    day_sleep_min: float = 0.0
    night_sleep_min: float | None = None
    awake_min: float = 0.0
    settle: list[float] = field(default_factory=list)
    night_wakings: int = 0
    longest_stretch_min: float | None = None
    day_length_min: float | None = None
    complete: bool = False  # есть ночь и следующий подъём

    @property
    def total_sleep_min(self) -> float | None:
        if self.night_sleep_min is None:
            return None
        return self.day_sleep_min + self.night_sleep_min

    @property
    def naps_count(self) -> int:
        return len(self.naps)


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def _windows_for_day(wake: datetime, naps: list[Sleep], bedtime: datetime | None, night: Sleep | None,
                     now: datetime) -> list[Window]:
    out: list[Window] = []
    short = short_nap_minutes()
    prev_end = wake
    prev_nap: Sleep | None = None
    for i, nap in enumerate(naps):
        if nap.start is None:
            continue
        if i == 0:
            kind = "first"
        elif prev_nap is not None and prev_nap.net_minutes(now) < short:
            kind = "after_short"
        else:
            kind = "regular"
        out.append(Window(prev_end, nap.start, minutes_between(prev_end, nap.start), kind, nap.settle_minutes()))
        if nap.end is None:
            return out
        prev_end = nap.end
        prev_nap = nap
    if bedtime is not None:
        settle = night.settle_minutes() if night else None
        out.append(Window(prev_end, bedtime, minutes_between(prev_end, bedtime), "before_night", settle))
    return out


def build_days(sleeps: list[Sleep], tzname: str, now: datetime) -> list[DayStats]:
    """Разбить записи сна на «сутки малыша». Последний день может быть незавершённым (сегодня)."""
    items = sorted([s for s in sleeps if s.start is not None], key=lambda s: s.start)
    nights = [s for s in items if s.kind == "night"]
    days: list[DayStats] = []
    for i, night in enumerate(nights):
        if night.end is None:
            continue
        wake = night.end
        nxt = nights[i + 1] if i + 1 < len(nights) else None
        bedtime = nxt.start if nxt else None
        limit = bedtime or now
        naps = [s for s in items if s.kind != "night" and wake <= s.start < limit]
        d = DayStats(date=local_date(wake, tzname), wake_at=wake, bedtime=bedtime, naps=naps, night=nxt)
        d.day_sleep_min = sum(n.net_minutes(now) for n in naps)
        end = bedtime or now
        nap_inside = sum(min(n.gross_minutes(now), minutes_between(n.start, end)) for n in naps)
        d.awake_min = max(0.0, minutes_between(wake, end) - nap_inside)
        d.windows = _windows_for_day(wake, naps, bedtime, nxt, now)
        d.settle = [x for x in (n.settle_minutes() for n in naps) if x is not None]
        if nxt is not None:
            if nxt.settle_minutes() is not None:
                d.settle.append(nxt.settle_minutes())
            if nxt.end is not None:
                d.night_sleep_min = nxt.net_minutes(now)
                d.next_wake = nxt.end
                d.day_length_min = minutes_between(wake, nxt.end)
                d.night_wakings = len(nxt.wakings)
                stretches = nxt.stretches(now)
                d.longest_stretch_min = max(stretches) if stretches else None
                d.complete = True
        days.append(d)
    return days


# ---------- агрегаты для экрана «Статистика» ----------

def _avg(values: list[float]) -> float | None:
    vals = [v for v in values if v is not None]
    return mean(vals) if vals else None


def _in_norm(value: float | None, rng: tuple[int, int]) -> str:
    if value is None:
        return "unknown"
    if value < rng[0]:
        return "below"
    if value > rng[1]:
        return "above"
    return "ok"


def hours_grid(sleeps: list[Sleep], tzname: str, dates: list[date], now: datetime) -> list[dict]:
    """24-часовая сетка по календарным дням: отрезки сна в минутах от полуночи."""
    rows = []
    for d in dates:
        day_start = local_dt(d, 0, tzname)
        day_end = local_dt(d, 1440, tzname)
        segments = []
        total = 0.0
        nap_count = 0
        for s in sleeps:
            if s.start is None:
                continue
            s_end = s.end or now
            pieces = [(s.start, s_end)]
            # вырезаем ночные пробуждения
            for w in sorted(s.wakings, key=lambda x: x.start):
                w_end = w.end or now
                new = []
                for a, b in pieces:
                    if w.start >= b or w_end <= a:
                        new.append((a, b))
                        continue
                    if w.start > a:
                        new.append((a, w.start))
                    if w_end < b:
                        new.append((w_end, b))
                pieces = new
            touched = False
            for a, b in pieces:
                a2, b2 = max(a, day_start), min(b, day_end)
                if b2 <= a2:
                    continue
                touched = True
                frm = minutes_between(day_start, a2)
                to = minutes_between(day_start, b2)
                segments.append({"from": round(frm), "to": round(to), "kind": s.kind, "open": s.end is None})
                total += to - frm
            if touched and s.kind != "night" and day_start <= s.start < day_end:
                nap_count += 1
        now_min = round(minutes_between(day_start, now)) if day_start <= now < day_end else None
        rows.append({"date": d.isoformat(), "segments": segments, "total_min": round(total),
                     "naps": nap_count, "now_min": now_min})
    return rows


def _trend(values: list[float]) -> float:
    """Наклон линейной регрессии (ед./день)."""
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 3:
        return 0.0
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    mx, my = mean(xs), mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den


def best_window(days: list[DayStats]) -> float | None:
    """Окно, после которого малыш засыпает быстрее всего (корзины по 10 минут)."""
    buckets: dict[int, list[float]] = {}
    for d in days:
        for w in d.windows:
            if w.settle_after is None:
                continue
            key = int(w.minutes // 10) * 10
            buckets.setdefault(key, []).append(w.settle_after)
    good = {k: mean(v) for k, v in buckets.items() if len(v) >= 2}
    if not good:
        all_w = [w.minutes for d in days for w in d.windows]
        return median(all_w) if all_w else None
    best = min(good, key=lambda k: (good[k], k))
    return best + 5


def weekly_stats(sleeps: list[Sleep], tzname: str, now: datetime, norm: Norm, days_back: int = 7) -> dict:
    """Все данные для вкладки «Статистика» за последние days_back суток."""
    today = local_date(now, tzname)
    all_days = build_days(sleeps, tzname, now)
    since = today - timedelta(days=days_back - 1)
    days = [d for d in all_days if d.date >= since]
    complete = [d for d in days if d.complete]
    dates = [since + timedelta(days=i) for i in range(days_back)]
    by_date = {d.date: d for d in days}

    total_avg = _avg([d.total_sleep_min for d in complete])
    awake_vals = [d.awake_min for d in complete]
    awake_avg = _avg(awake_vals)
    windows_all = [w.minutes for d in complete for w in d.windows]
    window_avg = _avg(windows_all)
    settle_all = [x for d in days for x in d.settle]
    settle_avg = _avg(settle_all)
    ww_lo = min(v[0] for v in norm.wake_window.values())
    ww_hi = max(v[1] for v in norm.wake_window.values())

    cards = {
        "total_sleep": {"value": total_avg, "norm": list(norm.total_sleep), "status": _in_norm(total_avg, norm.total_sleep)},
        "awake_day": {"value": awake_avg, "norm": list(norm.awake_day), "status": _in_norm(awake_avg, norm.awake_day)},
        "wake_window": {"value": window_avg, "norm": [ww_lo, ww_hi], "status": _in_norm(window_avg, (ww_lo, ww_hi))},
        "settle": {"value": settle_avg, "norm": [0, 20], "status": _in_norm(settle_avg, (0, 20))},
    }

    sleep_by_day = []
    settle_by_day = []
    awake_by_day = []
    windows_table = []
    day_length = []
    night_rows = []
    regime_rows = []
    for dt in dates:
        d = by_date.get(dt)
        is_today = dt == today
        if d is None:
            sleep_by_day.append({"date": dt.isoformat(), "night": None, "day": None, "today": is_today})
            settle_by_day.append({"date": dt.isoformat(), "avg": None, "max": None})
            awake_by_day.append({"date": dt.isoformat(), "value": None, "arrow": None, "today": is_today})
            windows_table.append({"date": dt.isoformat(), "windows": []})
            day_length.append({"date": dt.isoformat(), "value": None})
            night_rows.append({"date": dt.isoformat(), "wakings": None, "longest": None})
            regime_rows.append({"date": dt.isoformat(), "wake": None, "bedtime": None})
            continue
        sleep_by_day.append({
            "date": dt.isoformat(),
            "night": round(d.night_sleep_min) if d.night_sleep_min is not None else None,
            "day": round(d.day_sleep_min),
            "naps": d.naps_count,
            "today": is_today or not d.complete,
        })
        settle_by_day.append({
            "date": dt.isoformat(),
            "avg": round(mean(d.settle)) if d.settle else None,
            "max": round(max(d.settle)) if d.settle else None,
        })
        awake_by_day.append({"date": dt.isoformat(), "value": round(d.awake_min), "arrow": None,
                             "today": is_today or not d.complete})
        windows_table.append({
            "date": dt.isoformat(),
            "windows": [{"start": local_minutes(w.start, tzname), "minutes": round(w.minutes), "type": w.type,
                         "in_norm": norm.ww(w.type)[0] * 0.85 <= w.minutes <= norm.ww(w.type)[1] * 1.15}
                        for w in d.windows],
        })
        day_length.append({"date": dt.isoformat(), "value": round(d.day_length_min) if d.day_length_min else None})
        night_rows.append({
            "date": dt.isoformat(),
            "wakings": d.night_wakings if d.complete else None,
            "longest": round(d.longest_stretch_min) if d.longest_stretch_min else None,
        })
        regime_rows.append({
            "date": dt.isoformat(),
            "wake": local_minutes(d.wake_at, tzname),
            "bedtime": local_minutes(d.bedtime, tzname) if d.bedtime else None,
        })

    # зелёная полоса «обычно для малыша за неделю»
    band_lo = percentile(awake_vals, 0.25)
    band_hi = percentile(awake_vals, 0.75)
    for row in awake_by_day:
        v = row["value"]
        if v is None or band_lo is None or row["today"]:
            continue
        row["arrow"] = "up" if v > band_hi + 5 else "down" if v < band_lo - 5 else "ok"

    # режим
    wakes = [local_minutes(d.wake_at, tzname) for d in days]
    beds = [local_minutes(d.bedtime, tzname) for d in days if d.bedtime]

    def _regime(vals: list[int]) -> dict:
        if not vals:
            return {"avg": None, "min": None, "max": None, "stable": None}
        avg = circular_mean_minutes(vals)
        # диапазон относительно среднего (через полночь)
        diffs = [((v - avg + 720) % 1440) - 720 for v in vals]
        spread = max(diffs) - min(diffs)
        return {"avg": avg, "min": (avg + min(diffs)) % 1440, "max": (avg + max(diffs)) % 1440,
                "stable": spread <= 60, "spread": spread}

    regime = {"wake": _regime(wakes), "bedtime": _regime(beds), "days": regime_rows}

    # выводы
    conclusions = {}
    if total_avg is not None:
        if total_avg < norm.total_sleep[0]:
            conclusions["sleep"] = f"Сна маловато, {fmt_dur(total_avg)}"
        elif total_avg > norm.total_sleep[1]:
            conclusions["sleep"] = f"Сна больше ориентира, {fmt_dur(total_avg)} — так тоже бывает"
        else:
            conclusions["sleep"] = f"Сна хватает, {fmt_dur(total_avg)}"
    if windows_all:
        ok_share = sum(1 for d in complete for w in d.windows
                       if norm.ww(w.type)[0] * 0.85 <= w.minutes <= norm.ww(w.type)[1] * 1.15) / len(windows_all)
        conclusions["windows"] = (f"Окна верные, ~{fmt_dur(window_avg)}" if ok_share >= 0.7
                                  else f"Окна часто вне ориентира, в среднем ~{fmt_dur(window_avg)}")
    bw = best_window(complete)
    if bw:
        conclusions["best_window"] = f"Лучшее окно для сна — около {fmt_dur(bw)}"
    if settle_avg is not None:
        conclusions["settle"] = ("Засыпает легко" if settle_avg <= 15
                                 else "Укладывание долгое — попробуйте начинать чуть раньше")
    if awake_avg is not None:
        conclusions["awake"] = f"Обычно бодрствует {fmt_dur(band_lo)}–{fmt_dur(band_hi)} за день"
    longest = [d.longest_stretch_min for d in complete if d.longest_stretch_min]
    wak = [d.night_wakings for d in complete]
    if longest:
        conclusions["night"] = (f"Самый длинный кусок ночью — до {fmt_dur(max(longest))}, "
                                f"пробуждений в среднем {mean(wak):.1f}".replace(".", ","))
    hints = _awake_hints(awake_by_day, band_lo, band_hi, norm)

    # «Ещё по неделе» — более длинный горизонт (14 дней) для трендов
    insights = _week_insights(all_days, today, norm)

    return {
        "cards": cards,
        "sleep_by_day": sleep_by_day,
        "settle_by_day": settle_by_day,
        "awake_by_day": awake_by_day,
        "awake_band": [band_lo, band_hi],
        "awake_hints": hints,
        "windows_table": windows_table,
        "window_avg": window_avg,
        "best_window": bw,
        "day_length": day_length,
        "regime": regime,
        "night": night_rows,
        "hours_grid": hours_grid(sleeps, tzname, dates, now),
        "conclusions": conclusions,
        "insights": insights,
        "norm": {
            "total_sleep": list(norm.total_sleep),
            "awake_day": list(norm.awake_day),
            "wake_window": {k: list(v) for k, v in norm.wake_window.items()},
            "naps": list(norm.naps),
        },
        "complete_days": len(complete),
    }


def _awake_hints(rows: list[dict], lo: float | None, hi: float | None, norm: Norm) -> list[str]:
    out = []
    if lo is None:
        return ["Нужно ещё пару дней отметок, чтобы увидеть обычный ритм."]
    ups = sum(1 for r in rows if r["arrow"] == "up")
    downs = sum(1 for r in rows if r["arrow"] == "down")
    if ups >= 2:
        out.append("В дни со стрелкой ↑ малыш бодрствовал дольше обычного — к вечеру может накопиться усталость.")
    if downs >= 2:
        out.append("В дни со стрелкой ↓ бодрствование было короче — возможно, дневные сны затянулись.")
    if hi is not None and hi > norm.awake_day[1]:
        out.append("Обычное бодрствование выше ориентира по возрасту. Попробуйте укладывать чуть раньше.")
    if lo is not None and lo < norm.awake_day[0]:
        out.append("Обычное бодрствование ниже ориентира — это нормально, если малыш бодр и спокоен.")
    if not out:
        out.append("Бодрствование ровное — так держать.")
    return out


def _week_insights(all_days: list[DayStats], today: date, norm: Norm) -> list[str]:
    recent = [d for d in all_days if d.complete and d.date >= today - timedelta(days=14)]
    out = []
    if len(recent) < 4:
        return ["Пока мало данных для выводов по неделе — продолжайте отмечать сон."]
    longest = [d.longest_stretch_min for d in recent]
    slope = _trend(longest)
    if slope > 3:
        out.append("Самый длинный кусок сна ночью растёт.")
    elif slope < -3:
        out.append("Самый длинный кусок сна ночью стал короче — так бывает при скачках и зубках.")
    else:
        out.append("Ночной сон стабилен.")
    nights = [d.night_sleep_min or 0 for d in recent]
    days_ = [d.day_sleep_min for d in recent]
    if mean(nights) > 2 * mean(days_) and max(x or 0 for x in longest) >= 300:
        out.append("Малыш различает день и ночь: ночью спит заметно дольше.")
    totals = [d.total_sleep_min or 0 for d in recent]
    if _trend(totals) < -5:
        out.append("Суточный сон понемногу сокращается — с возрастом это ожидаемо.")
    naps = [d.naps_count for d in recent]
    if naps and max(naps) - min(naps) >= 2:
        out.append("Число дневных снов меняется день ото дня — возможно, идёт переход на меньшее число снов.")
    return out
