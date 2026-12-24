"""Офлайн-геокодинг: название города → IANA-часовой пояс."""
from __future__ import annotations

import re
from datetime import datetime

from app.core.timeutil import tz

_CITIES: dict[str, str] = {
    # Россия
    "москва": "Europe/Moscow", "санкт-петербург": "Europe/Moscow", "петербург": "Europe/Moscow",
    "спб": "Europe/Moscow", "питер": "Europe/Moscow", "казань": "Europe/Moscow", "нижний новгород": "Europe/Moscow",
    "воронеж": "Europe/Moscow", "ростов-на-дону": "Europe/Moscow", "ростов": "Europe/Moscow",
    "краснодар": "Europe/Moscow", "сочи": "Europe/Moscow", "ярославль": "Europe/Moscow", "тула": "Europe/Moscow",
    "рязань": "Europe/Moscow", "тверь": "Europe/Moscow", "иваново": "Europe/Moscow", "владимир": "Europe/Moscow",
    "калуга": "Europe/Moscow", "смоленск": "Europe/Moscow", "брянск": "Europe/Moscow", "курск": "Europe/Moscow",
    "белгород": "Europe/Moscow", "орёл": "Europe/Moscow", "орел": "Europe/Moscow", "липецк": "Europe/Moscow",
    "тамбов": "Europe/Moscow", "пенза": "Europe/Moscow", "чебоксары": "Europe/Moscow", "йошкар-ола": "Europe/Moscow",
    "киров": "Europe/Kirov", "вологда": "Europe/Moscow", "архангельск": "Europe/Moscow", "мурманск": "Europe/Moscow",
    "петрозаводск": "Europe/Moscow", "великий новгород": "Europe/Moscow", "псков": "Europe/Moscow",
    "ставрополь": "Europe/Moscow", "махачкала": "Europe/Moscow", "грозный": "Europe/Moscow",
    "владикавказ": "Europe/Moscow", "нальчик": "Europe/Moscow", "симферополь": "Europe/Simferopol",
    "севастополь": "Europe/Simferopol", "калининград": "Europe/Kaliningrad", "самара": "Europe/Samara",
    "тольятти": "Europe/Samara", "ижевск": "Europe/Samara", "ульяновск": "Europe/Ulyanovsk",
    "саратов": "Europe/Saratov", "волгоград": "Europe/Volgograd", "астрахань": "Europe/Astrakhan",
    "екатеринбург": "Asia/Yekaterinburg", "челябинск": "Asia/Yekaterinburg", "пермь": "Asia/Yekaterinburg",
    "уфа": "Asia/Yekaterinburg", "тюмень": "Asia/Yekaterinburg", "оренбург": "Asia/Yekaterinburg",
    "курган": "Asia/Yekaterinburg", "магнитогорск": "Asia/Yekaterinburg", "сургут": "Asia/Yekaterinburg",
    "ханты-мансийск": "Asia/Yekaterinburg", "нижневартовск": "Asia/Yekaterinburg",
    "омск": "Asia/Omsk", "новосибирск": "Asia/Novosibirsk", "томск": "Asia/Tomsk", "барнаул": "Asia/Barnaul",
    "новокузнецк": "Asia/Novokuznetsk", "кемерово": "Asia/Novokuznetsk", "красноярск": "Asia/Krasnoyarsk",
    "норильск": "Asia/Krasnoyarsk", "абакан": "Asia/Krasnoyarsk", "кызыл": "Asia/Krasnoyarsk",
    "иркутск": "Asia/Irkutsk", "улан-удэ": "Asia/Irkutsk", "братск": "Asia/Irkutsk", "чита": "Asia/Chita",
    "якутск": "Asia/Yakutsk", "благовещенск": "Asia/Yakutsk", "владивосток": "Asia/Vladivostok",
    "хабаровск": "Asia/Vladivostok", "уссурийск": "Asia/Vladivostok", "находка": "Asia/Vladivostok",
    "комсомольск-на-амуре": "Asia/Vladivostok", "южно-сахалинск": "Asia/Sakhalin", "магадан": "Asia/Magadan",
    "петропавловск-камчатский": "Asia/Kamchatka", "анадырь": "Asia/Anadyr",
    # СНГ и соседи
    "минск": "Europe/Minsk", "гомель": "Europe/Minsk", "брест": "Europe/Minsk", "гродно": "Europe/Minsk",
    "киев": "Europe/Kyiv", "киiв": "Europe/Kyiv", "харьков": "Europe/Kyiv", "одесса": "Europe/Kyiv",
    "днепр": "Europe/Kyiv", "львов": "Europe/Kyiv", "кишинёв": "Europe/Chisinau", "кишинев": "Europe/Chisinau",
    "астана": "Asia/Almaty", "алматы": "Asia/Almaty", "алма-ата": "Asia/Almaty", "шымкент": "Asia/Almaty",
    "караганда": "Asia/Almaty", "актобе": "Asia/Aqtobe", "атырау": "Asia/Atyrau", "актау": "Asia/Aqtau",
    "ташкент": "Asia/Tashkent", "самарканд": "Asia/Samarkand", "бишкек": "Asia/Bishkek", "ош": "Asia/Bishkek",
    "душанбе": "Asia/Dushanbe", "ашхабад": "Asia/Ashgabat", "баку": "Asia/Baku", "ереван": "Asia/Yerevan",
    "тбилиси": "Asia/Tbilisi", "батуми": "Asia/Tbilisi", "рига": "Europe/Riga", "вильнюс": "Europe/Vilnius",
    "таллин": "Europe/Tallinn", "таллинн": "Europe/Tallinn",
    # Мир
    "лондон": "Europe/London", "париж": "Europe/Paris", "берлин": "Europe/Berlin", "мюнхен": "Europe/Berlin",
    "вена": "Europe/Vienna", "прага": "Europe/Prague", "варшава": "Europe/Warsaw", "рим": "Europe/Rome",
    "милан": "Europe/Rome", "мадрид": "Europe/Madrid", "барселона": "Europe/Madrid", "лиссабон": "Europe/Lisbon",
    "амстердам": "Europe/Amsterdam", "брюссель": "Europe/Brussels", "цюрих": "Europe/Zurich",
    "женева": "Europe/Zurich", "стокгольм": "Europe/Stockholm", "хельсинки": "Europe/Helsinki",
    "осло": "Europe/Oslo", "копенгаген": "Europe/Copenhagen", "афины": "Europe/Athens",
    "белград": "Europe/Belgrade", "будапешт": "Europe/Budapest", "бухарест": "Europe/Bucharest",
    "софия": "Europe/Sofia", "стамбул": "Europe/Istanbul", "анталья": "Europe/Istanbul", "анкара": "Europe/Istanbul",
    "лимассол": "Asia/Nicosia", "никосия": "Asia/Nicosia", "тель-авив": "Asia/Jerusalem",
    "иерусалим": "Asia/Jerusalem", "хайфа": "Asia/Jerusalem", "дубай": "Asia/Dubai", "абу-даби": "Asia/Dubai",
    "доха": "Asia/Qatar", "каир": "Africa/Cairo", "дели": "Asia/Kolkata", "гоа": "Asia/Kolkata",
    "мумбаи": "Asia/Kolkata", "бангкок": "Asia/Bangkok", "пхукет": "Asia/Bangkok", "паттайя": "Asia/Bangkok",
    "бали": "Asia/Makassar", "денпасар": "Asia/Makassar", "джакарта": "Asia/Jakarta", "ханой": "Asia/Bangkok",
    "хошимин": "Asia/Ho_Chi_Minh", "нячанг": "Asia/Ho_Chi_Minh", "куала-лумпур": "Asia/Kuala_Lumpur",
    "сингапур": "Asia/Singapore", "пекин": "Asia/Shanghai", "шанхай": "Asia/Shanghai", "гонконг": "Asia/Hong_Kong",
    "сеул": "Asia/Seoul", "токио": "Asia/Tokyo", "сидней": "Australia/Sydney", "мельбурн": "Australia/Melbourne",
    "нью-йорк": "America/New_York", "майами": "America/New_York", "вашингтон": "America/New_York",
    "бостон": "America/New_York", "торонто": "America/Toronto", "чикаго": "America/Chicago",
    "денвер": "America/Denver", "лос-анджелес": "America/Los_Angeles", "сан-франциско": "America/Los_Angeles",
    "сиэтл": "America/Los_Angeles", "ванкувер": "America/Vancouver", "мехико": "America/Mexico_City",
    "канкун": "America/Cancun", "буэнос-айрес": "America/Argentina/Buenos_Aires", "сан-паулу": "America/Sao_Paulo",
    "рио-де-жанейро": "America/Sao_Paulo",
    # латиница
    "moscow": "Europe/Moscow", "london": "Europe/London", "berlin": "Europe/Berlin", "paris": "Europe/Paris",
    "new york": "America/New_York", "dubai": "Asia/Dubai", "tbilisi": "Asia/Tbilisi", "yerevan": "Asia/Yerevan",
    "almaty": "Asia/Almaty", "astana": "Asia/Almaty", "minsk": "Europe/Minsk", "limassol": "Asia/Nicosia",
    "belgrade": "Europe/Belgrade", "istanbul": "Europe/Istanbul", "bangkok": "Asia/Bangkok",
}


def _norm(s: str) -> str:
    s = s.lower().replace("ё", "е").strip()
    s = re.sub(r"^(г\.|город)\s*", "", s)
    s = re.sub(r"[\s_]+", " ", s)
    return s.strip(" .,")


_INDEX = {_norm(k): v for k, v in _CITIES.items()}


def find_timezone(city: str) -> str | None:
    key = _norm(city)
    if not key:
        return None
    if key in _INDEX:
        return _INDEX[key]
    key2 = key.replace(" ", "-")
    if key2 in _INDEX:
        return _INDEX[key2]
    # префиксное совпадение для опечаток в окончании: «Новосибирске»
    for name, zone in _INDEX.items():
        if len(key) >= 5 and len(name) >= 4 and (name.startswith(key[:-1]) or key.startswith(name)):
            return zone
    return None


def offset_zone(hours: int) -> str:
    """UTC+3 → Etc/GMT-3 (в базе IANA знак инвертирован)."""
    if hours == 0:
        return "Etc/UTC"
    return f"Etc/GMT{'-' if hours > 0 else '+'}{abs(hours)}"


def utc_offset_label(zone: str, at: datetime | None = None) -> str:
    at = at or datetime.now(tz("UTC"))
    off = at.astimezone(tz(zone)).utcoffset()
    total = int(off.total_seconds() // 60) if off else 0
    sign = "+" if total >= 0 else "−"
    h, m = divmod(abs(total), 60)
    return f"UTC{sign}{h}" + (f":{m:02d}" if m else "")
