from datetime import timedelta

from app.core.domain import Sleep
from app.core.hints import compute_hints, is_quiet
from app.core.schedule import SleepState, Suggestion
from app.core.timeutil import local_dt
from app.models import DEFAULT_NOTIFY
from tests.conftest import TODAY, TZ


def L(h, m=0):
    return local_dt(TODAY, h * 60 + m, TZ)


def hints(state, now, norm, sugg=None, notify=None, special=False, last_mark=None):
    return compute_hints(state=state, suggestion=sugg, norm=norm, now=now, tzname=TZ,
                         notify=notify or dict(DEFAULT_NOTIFY), special_day=special, child_id=1, user_id=2,
                         wake_range=(420, 540), last_mark_at=last_mark,
                         windows={"first": 85, "regular": 90, "after_short": 77, "before_night": 117})


def test_quiet_hours():
    assert is_quiet(23 * 60, "22-7")
    assert is_quiet(6 * 60 + 59, "22-7")
    assert not is_quiet(12 * 60, "22-7")
    assert not is_quiet(22 * 60 + 30, "23-6")
    assert is_quiet(21 * 60 + 30, "21-8")
    assert not is_quiet(3 * 60, "off")


def test_put_down_lead(norm3):
    state = SleepState("awake", since=L(9), last_wake=L(9), day_wake=L(9))
    sg = Suggestion(at=L(10, 25), window_min=85, window_type="first", is_night=False, based_on="norm", last_wake=L(9))
    hs = hints(state, L(10, 12), norm3, sg)
    assert [h.kind for h in hs] == ["put_down"]
    assert "10:25" in hs[0].text
    notify = dict(DEFAULT_NOTIFY, put_down_lead=5)
    assert hints(state, L(10, 12), norm3, sg, notify=notify) == []
    notify = dict(DEFAULT_NOTIFY, put_down=False)
    assert hints(state, L(10, 12), norm3, sg, notify=notify) == []


def test_put_down_dedupe_key_stable(norm3):
    state = SleepState("awake", since=L(9), last_wake=L(9), day_wake=L(9))
    sg1 = Suggestion(at=L(10, 25), window_min=85, window_type="first", is_night=False, based_on="norm", last_wake=L(9))
    sg2 = Suggestion(at=L(10, 27), window_min=87, window_type="first", is_night=False, based_on="norm", last_wake=L(9))
    k1 = hints(state, L(10, 15), norm3, sg1)[0].dedupe_key
    k2 = hints(state, L(10, 16), norm3, sg2)[0].dedupe_key
    assert k1 == k2


def test_settling_long(norm3):
    s = Sleep(start=None, settle_start=L(21))
    state = SleepState("settling", current=s, since=L(21))
    assert hints(state, L(21, 20), norm3) == []
    assert [h.kind for h in hints(state, L(21, 26), norm3)] == ["settling_long"]


def test_long_nap_and_special_day(norm3):
    nap = Sleep(start=L(12), end=None, kind="day")
    state = SleepState("sleeping", current=nap, since=L(12))
    now = L(12) + timedelta(minutes=norm3.max_nap + 5)
    assert "long_nap" in [h.kind for h in hints(state, now, norm3)]
    assert "long_nap" not in [h.kind for h in hints(state, now, norm3, special=True)]


def test_forgot_mark(norm3):
    state = SleepState("awake", since=L(9), last_wake=L(9), day_wake=L(9))
    assert [h.kind for h in hints(state, L(12, 30), norm3)] == ["forgot"]


def test_good_morning(norm3):
    night = Sleep(start=L(20) - timedelta(days=1), end=None, kind="night")
    state = SleepState("sleeping", current=night, since=night.start)
    assert [h.kind for h in hints(state, L(9, 30), norm3)] == ["good_morning"]
    assert hints(state, L(8, 0), norm3) == []


def test_no_marks(norm3):
    state = SleepState("awake", since=L(9), last_wake=L(9), day_wake=L(9))
    hs = hints(state, L(12), norm3, last_mark=L(12) - timedelta(hours=13),
               notify=dict(DEFAULT_NOTIFY, forgot=False))
    assert [h.kind for h in hs] == ["no_marks"]
