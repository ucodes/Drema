from datetime import date, timedelta

from app.core.domain import Sleep, Waking
from app.core.stats import build_days, percentile, weekly_stats
from app.core.timeutil import local_dt
from tests.conftest import NOW, TZ


def L(d, h, m=0):
    return local_dt(d, h * 60 + m, TZ)


def test_percentile():
    assert percentile([1, 2, 3, 4, 5], 0.5) == 3
    assert percentile([], 0.5) is None
    assert percentile([10], 0.25) == 10


def test_build_days_simple():
    d0, d1 = date(2026, 3, 1), date(2026, 3, 2)
    sleeps = [
        Sleep(start=L(date(2026, 2, 28), 20, 30), end=L(d0, 8), kind="night"),
        Sleep(start=L(d0, 9, 30), end=L(d0, 10, 30), kind="day", settle_start=L(d0, 9, 20)),
        Sleep(start=L(d0, 12, 0), end=L(d0, 12, 40), kind="day"),
        Sleep(start=L(d0, 20, 0), end=L(d1, 8, 0), kind="night",
              wakings=[Waking(start=L(d1, 2, 0), end=L(d1, 2, 30))]),
    ]
    days = build_days(sleeps, TZ, L(d1, 9))
    d = days[0]
    assert d.date == d0
    assert d.complete
    assert d.day_sleep_min == 100
    assert d.night_sleep_min == 12 * 60 - 30
    assert d.awake_min == 12 * 60 - 100
    assert [w.type for w in d.windows] == ["first", "regular", "before_night"]
    assert d.windows[0].minutes == 90
    assert d.windows[-1].minutes == 440
    assert d.settle == [10]
    assert d.night_wakings == 1
    assert d.longest_stretch_min == 360  # 20:00 → 02:00
    assert d.day_length_min == 24 * 60


def test_weekly_on_demo(demo, norm3):
    st = weekly_stats(demo.sleeps, TZ, NOW, norm3, days_back=7)
    assert st["complete_days"] == 6
    assert st["cards"]["total_sleep"]["status"] == "ok"
    assert 936 <= st["cards"]["total_sleep"]["value"] <= 1026
    assert 380 <= st["cards"]["awake_day"]["value"] <= 487
    assert 4 <= st["cards"]["settle"]["value"] <= 9
    assert st["conclusions"]["sleep"].startswith("Сна хватает")
    assert st["conclusions"]["windows"].startswith("Окна верные")
    assert 90 <= st["window_avg"] <= 105  # ~1 ч 37 мин
    assert len(st["sleep_by_day"]) == 7
    assert st["sleep_by_day"][-1]["today"] is True
    lengths = [r["value"] for r in st["day_length"] if r["value"]]
    assert lengths and all(1405 <= v <= 1436 for v in lengths)
    assert 515 <= st["regime"]["wake"]["avg"] <= 610
    assert 1201 <= st["regime"]["bedtime"]["avg"] <= 1263
    lo, hi = st["awake_band"]
    assert 380 <= lo <= hi <= 487
    assert any(r["arrow"] for r in st["awake_by_day"])
    assert len(st["hours_grid"]) == 7
    assert all(row["total_min"] > 0 for row in st["hours_grid"])
    nights = [r for r in st["night"] if r["wakings"] is not None]
    assert all(0 <= r["wakings"] <= 1 and 473 <= r["longest"] <= 776 for r in nights)
    assert st["insights"]


def test_hours_grid_splits_midnight(demo, norm3):
    st = weekly_stats(demo.sleeps, TZ, NOW, norm3, days_back=7)
    row = st["hours_grid"][3]
    # ночь начинается вечером и продолжается после полуночи следующего дня
    assert any(seg["kind"] == "night" and seg["to"] == 1440 for seg in row["segments"])
    assert any(seg["kind"] == "night" and seg["from"] == 0 for seg in row["segments"])


def test_stats_empty():
    from app.core.norms import norm_for_age_days

    st = weekly_stats([], TZ, NOW, norm_for_age_days(100))
    assert st["complete_days"] == 0
    assert st["cards"]["total_sleep"]["value"] is None
    assert "sleep" not in st["conclusions"]
