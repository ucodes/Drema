"""Демо-данные соответствуют реальному профилю 3-месячного малыша (раздел 8 ТЗ)."""
from datetime import timedelta

from app.core.timeutil import local_minutes
from app.demo.generator import PROFILE
from tests.conftest import NOW, TODAY, TZ


def within(v, rng):
    return rng[0] <= v <= rng[1]


def test_has_30_days(demo_days):
    complete = [d for d in demo_days if d.complete]
    assert len(complete) >= 28


def test_daily_sleep_ranges(demo_days):
    for d in (d for d in demo_days if d.complete):
        assert within(d.total_sleep_min, PROFILE["total_sleep"]), d.date
        assert within(d.night_sleep_min, PROFILE["night_sleep"]), d.date
        assert within(d.day_sleep_min, PROFILE["day_sleep"]), d.date
        assert within(d.naps_count, PROFILE["naps"]), d.date


def test_windows_ranges(demo_days):
    for d in (d for d in demo_days if d.complete):
        assert d.windows[0].type == "first"
        assert within(d.windows[0].minutes, PROFILE["ww_first"])
        assert d.windows[-1].type == "before_night"
        assert within(d.windows[-1].minutes, PROFILE["ww_before_night"])
        for w in d.windows[1:-1]:
            assert within(w.minutes, PROFILE["ww_day"])


def test_awake_and_regime(demo_days):
    for d in (d for d in demo_days if d.complete):
        assert within(d.awake_min, PROFILE["awake_day"])
        assert within(local_minutes(d.wake_at, TZ), PROFILE["wake_time"])
        assert within(local_minutes(d.bedtime, TZ), PROFILE["bedtime"])


def test_settle_and_night(demo_days):
    for d in (d for d in demo_days if d.complete):
        assert all(within(x, PROFILE["settle"]) for x in d.settle)
        assert within(d.night_wakings, PROFILE["night_wakings"])
        assert within(d.longest_stretch_min, PROFILE["longest_stretch"])


def test_day_length_last_week(demo_days):
    since = TODAY - timedelta(days=6)
    week = [d for d in demo_days if d.complete and d.date >= since]
    assert len(week) == 6
    for d in week:
        assert within(d.day_length_min, PROFILE["day_length"]), (d.date, d.day_length_min)


def test_today_is_partial(demo_days):
    last = demo_days[-1]
    assert last.date == TODAY
    assert not last.complete
    assert last.wake_at <= NOW


def test_deterministic():
    from app.demo.generator import generate

    a = generate(NOW, TZ, seed=7)
    b = generate(NOW, TZ, seed=7)
    assert [(s.start, s.end) for s in a.sleeps] == [(s.start, s.end) for s in b.sleeps]
