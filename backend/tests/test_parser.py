from datetime import date, datetime, timedelta

import pytest

from app.core.parser import parse_line, parse_message, parse_time_only
from app.core.timeutil import local_dt, to_local

TZ = "Europe/Moscow"


def at(h: int, m: int = 0, d: date = date(2026, 3, 10), tz: str = TZ) -> datetime:
    return local_dt(d, h * 60 + m, tz)


NOW = at(15, 0)


def hm(dt: datetime, tz: str = TZ) -> str:
    return to_local(dt, tz).strftime("%H:%M")


def test_fell_absolute():
    ev = parse_line("уснул в 14:20", NOW, TZ)
    assert ev.action == "fell"
    assert ev.at == at(14, 20)
    assert not ev.ambiguous


def test_woke_relative_minutes():
    ev = parse_line("проснулся 10 минут назад", NOW, TZ)
    assert ev.action == "woke"
    assert ev.at == NOW - timedelta(minutes=10)


def test_fell_relative_female():
    ev = parse_line("Уснула 20 минут назад", NOW, TZ)
    assert ev.action == "fell"
    assert ev.at == NOW - timedelta(minutes=20)


def test_slept_range():
    ev = parse_line("спал с 13 до 14:30", NOW, TZ)
    assert ev.action == "slept"
    assert ev.start == at(13, 0)
    assert ev.end == at(14, 30)


def test_slept_range_dash():
    ev = parse_line("спала 13:05-14:40", NOW, TZ)
    assert (hm(ev.start), hm(ev.end)) == ("13:05", "14:40")


def test_slept_yesterday():
    ev = parse_line("вчера спал с 13 до 15", NOW, TZ)
    assert ev.start == at(13, 0, date(2026, 3, 9))
    assert ev.end == at(15, 0, date(2026, 3, 9))


def test_slept_duration_only():
    ev = parse_line("спал 40 минут", NOW, TZ)
    assert ev.end == NOW
    assert ev.start == NOW - timedelta(minutes=40)


def test_ambiguous_hour_asks():
    now = at(20, 40)
    ev = parse_line("уснула в 8", now, TZ)
    assert ev.ambiguous
    assert {hm(o) for o in ev.options} == {"08:00", "20:00"}


def test_hour_not_ambiguous_when_far():
    now = at(22, 0)
    ev = parse_line("уснула в 8", now, TZ)
    assert not ev.ambiguous
    assert hm(ev.at) == "20:00"


def test_period_word_resolves():
    ev = parse_line("проснулся в 9 утра", NOW, TZ)
    assert hm(ev.at) == "09:00"
    ev = parse_line("уснул в 8 вечера", at(22, 0), TZ)
    assert hm(ev.at) == "20:00"


def test_morning_wake_not_ambiguous():
    ev = parse_line("проснулся в 7:10", NOW, TZ)
    assert not ev.ambiguous
    assert ev.at == at(7, 10)


def test_settle():
    ev = parse_line("начали укладывать в 21:00", at(21, 10), TZ)
    assert ev.action == "settle"
    assert hm(ev.at) == "21:00"


def test_short_waking():
    ev = parse_line("просыпался на пару минут", NOW, TZ)
    assert ev.action == "woke_short"
    assert ev.at == NOW


def test_night_hint():
    ev = parse_line("уснул на ночь в 20:30", at(21, 0), TZ)
    assert ev.kind_hint == "night"
    assert hm(ev.at) == "20:30"


def test_hours_and_minutes_ago():
    ev = parse_line("проснулась 2 ч 10 мин назад", NOW, TZ)
    assert ev.at == NOW - timedelta(minutes=130)
    ev = parse_line("уснул полчаса назад", NOW, TZ)
    assert ev.at == NOW - timedelta(minutes=30)
    ev = parse_line("уснул час назад", NOW, TZ)
    assert ev.at == NOW - timedelta(minutes=60)


def test_across_midnight():
    now = at(0, 10, date(2026, 3, 11))
    ev = parse_line("уснул в 23:50", now, TZ)
    assert ev.at == at(23, 50, date(2026, 3, 10))


def test_timezone_respected():
    tz2 = "Asia/Yekaterinburg"
    now = local_dt(date(2026, 3, 10), 15 * 60, tz2)
    ev = parse_line("уснул в 14:20", now, tz2)
    assert hm(ev.at, tz2) == "14:20"
    assert ev.at != at(14, 20)  # в Москве это было бы другое UTC-время


def test_multiline():
    evs = parse_message("уснул в 10:15\nпроснулся в 11:40\nспал с 13 до 14:30", NOW, TZ)
    assert [e.action for e in evs] == ["fell", "woke", "slept"]


def test_not_recognized():
    assert parse_message("привет, как дела", NOW, TZ) == []


def test_verb_without_time_means_now():
    ev = parse_line("уснул", NOW, TZ)
    assert ev.at == NOW


@pytest.mark.parametrize("text,expected", [("14:20", "14:20"), ("в 14.05", "14:05")])
def test_time_only(text, expected):
    t, opts = parse_time_only(text, NOW, TZ)
    assert hm(t) == expected and not opts


def test_time_only_relative():
    t, _ = parse_time_only("15 минут назад", NOW, TZ)
    assert t == NOW - timedelta(minutes=15)


def test_slept_yesterday_said_late_evening():
    # «вчера 13:00», сказанное в 23:00 — 34 ч назад; раньше отсекалось лимитом 30 ч
    late = at(23, 0, date(2026, 3, 10))
    ev = parse_line("вчера спал с 13 до 14:30", late, TZ)
    assert ev.start == at(13, 0, date(2026, 3, 9))
    assert ev.end == at(14, 30, date(2026, 3, 9))
