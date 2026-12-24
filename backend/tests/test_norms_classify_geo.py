from datetime import date

from app.core.classify import classify_start, is_morning_zone, offer_evening_nap
from app.core.geo import find_timezone, offset_zone
from app.core.norms import corrected_age_days, format_age, norm_for, norm_for_age_days


def test_norm_for_three_months():
    n = norm_for_age_days(95)
    assert n.from_months == 3
    assert n.ww("first") == (75, 95)
    assert n.naps == (3, 4)


def test_corrected_age_for_premature():
    birth, due, today = date(2026, 1, 1), date(2026, 2, 15), date(2026, 5, 1)
    assert corrected_age_days(birth, due, today) == 120 - 45
    assert norm_for(birth, today, due).from_months == 2
    # доношенный — без коррекции
    assert corrected_age_days(birth, date(2026, 1, 8), today) == 120


def test_format_age():
    assert format_age(date(2026, 1, 1), date(2026, 1, 6)) == "5 дней"
    assert format_age(date(2026, 1, 1), date(2026, 1, 29)) == "4 недели"
    assert format_age(date(2025, 12, 5), date(2026, 3, 10)) == "3 мес 5 дн"
    assert format_age(date(2024, 12, 5), date(2026, 3, 10)) == "1 год 3 мес"


def test_classify_night_day():
    bed, wake = (19 * 60 + 30, 21 * 60 + 30), (7 * 60, 9 * 60)
    assert classify_start(20 * 60 + 30, bed, wake) == "night"
    assert classify_start(18 * 60 + 45, bed, wake) == "night"  # за 45 мин до отбоя
    assert classify_start(18 * 60, bed, wake) == "day"  # вечерний сон
    assert classify_start(3 * 60, bed, wake) == "night"
    assert classify_start(6 * 60, bed, wake) == "day"
    assert classify_start(13 * 60, bed, wake) == "day"


def test_morning_zone():
    wake = (7 * 60, 9 * 60)
    assert is_morning_zone(6 * 60, wake)
    assert not is_morning_zone(3 * 60, wake)
    assert not is_morning_zone(15 * 60, wake)


def test_offer_evening_nap():
    assert offer_evening_nap(60, 19 * 60 + 30, tracking_days=1)
    assert not offer_evening_nap(200, 19 * 60 + 30, tracking_days=1)
    assert offer_evening_nap(60, 19 * 60, tracking_days=10)
    assert not offer_evening_nap(100, 19 * 60, tracking_days=10)
    assert not offer_evening_nap(60, 2 * 60, tracking_days=1)


def test_geo():
    assert find_timezone("Казань") == "Europe/Moscow"
    assert find_timezone("г. Новосибирск") == "Asia/Novosibirsk"
    assert find_timezone("новосибирске") == "Asia/Novosibirsk"
    assert find_timezone("Нью Йорк") == "America/New_York"
    assert find_timezone("Екатеринбург") == "Asia/Yekaterinburg"
    assert find_timezone("Урюпинск-123") is None
    assert offset_zone(3) == "Etc/GMT-3"
    assert offset_zone(-5) == "Etc/GMT+5"
