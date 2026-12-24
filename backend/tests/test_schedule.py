from datetime import timedelta

from app.core.domain import ChildProfile, Sleep
from app.core.schedule import (
    current_state,
    effective_windows,
    expected_awake_day,
    first_nap_from_wake,
    next_sleep,
    personal_windows,
    plan_day,
)
from app.core.timeutil import fmt_hm, local_dt
from tests.conftest import NOW, TODAY, TZ


def L(h, m=0, d=TODAY):
    return local_dt(d, h * 60 + m, TZ)


def profile(**kw):
    return ChildProfile(birth_date=TODAY - timedelta(days=95), tz=TZ, **kw)


def night_ending(h, m=0):
    return Sleep(start=L(20, 30, TODAY - timedelta(days=1)), end=L(h, m), kind="night")


def test_personal_windows_from_demo(demo_days, norm3):
    pw = personal_windows(demo_days, norm3)
    assert pw is not None
    assert 78 <= pw["first"] <= 91
    assert 107 <= pw["before_night"] <= 133
    assert 75 <= pw["regular"] <= 100


def test_personal_windows_need_3_days(demo_days, norm3):
    assert personal_windows([d for d in demo_days if d.complete][:2], norm3) is None


def test_first_nap_after_morning(norm3):
    sleeps = [night_ending(9)]
    state = current_state(sleeps, L(9, 30))
    assert state.status == "awake" and state.day_wake == L(9)
    w = effective_windows(norm3, None)
    sg = next_sleep(state, profile(), norm3, w, norm3.bedtime, L(9, 30))
    assert sg.window_type == "first" and not sg.is_night
    assert fmt_hm(sg.at, TZ) == "10:25"  # 09:00 + 1 ч 25 мин (середина ориентира 3–4 мес)


def test_regular_nap_midday(norm3):
    sleeps = [night_ending(8), Sleep(start=L(13, 30), end=L(15), kind="day")]
    state = current_state(sleeps, L(15, 10))
    sg = next_sleep(state, profile(), norm3, effective_windows(norm3, None), norm3.bedtime, L(15, 10))
    assert not sg.is_night
    assert sg.at == L(15) + timedelta(minutes=norm3.ww_mid("regular"))


def test_night_after_enough_naps(norm3):
    sleeps = [night_ending(7)] + [Sleep(start=L(h), end=L(h, 50), kind="day") for h in (8, 11, 14)] + \
             [Sleep(start=L(17), end=L(18), kind="day")]
    state = current_state(sleeps, L(18, 10))
    sg = next_sleep(state, profile(), norm3, effective_windows(norm3, None), norm3.bedtime, L(18, 10))
    assert sg.is_night and sg.window_type == "before_night"
    assert sg.at == L(18) + timedelta(minutes=norm3.ww_mid("before_night"))


def test_night_when_late(norm3):
    sleeps = [night_ending(8), Sleep(start=L(12), end=L(13), kind="day"), Sleep(start=L(17), end=L(18, 40), kind="day")]
    state = current_state(sleeps, L(18, 45))
    sg = next_sleep(state, profile(), norm3, effective_windows(norm3, None), norm3.bedtime, L(18, 45))
    assert sg.is_night


def test_no_suggestion_while_sleeping(norm3):
    sleeps = [night_ending(8), Sleep(start=L(10), end=None, kind="day")]
    state = current_state(sleeps, L(10, 30))
    assert state.status == "sleeping"
    assert next_sleep(state, profile(), norm3, effective_windows(norm3, None), norm3.bedtime, L(10, 30)) is None


def test_special_day_shortens(norm3):
    base = effective_windows(norm3, None)
    soft = effective_windows(norm3, None, special_day=True)
    assert soft["first"] == int(round(base["first"] * 0.9))
    assert all(soft[k] < base[k] for k in base)


def test_plan_day_ends_with_night(norm3):
    sleeps = [night_ending(9)]
    state = current_state(sleeps, L(9, 30))
    plan = plan_day(state, profile(), norm3, effective_windows(norm3, None), norm3.bedtime, L(9, 30))
    assert plan[0]["type"] == "first"
    assert plan[-1]["type"] == "before_night"
    assert 3 <= len(plan) <= norm3.naps[1] + 1


def test_demo_suggestion_plausible(demo, demo_days, norm3):
    state = current_state(demo.sleeps, NOW)
    pw = personal_windows(demo_days, norm3)
    sg = next_sleep(state, profile(), norm3, effective_windows(norm3, pw), norm3.bedtime, NOW, "personal")
    if state.status == "awake":
        assert sg is not None
        assert 75 <= sg.window_min <= 160
    assert 380 <= expected_awake_day(demo_days, norm3) <= 487


def test_first_nap_from_wake(norm3):
    window, at = first_nap_from_wake(9 * 60, norm3)
    assert window == 85 and at == 9 * 60 + 85
