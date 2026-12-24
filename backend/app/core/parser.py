"""Парсер текстовых отметок задним числом.

Примеры: «уснул в 14:20», «проснулся 10 минут назад», «спал с 13 до 14:30», «уснула 20 минут назад»,
«начали укладывать в 21:00», «просыпался на пару минут в 3:10», «уснул на ночь в 20:30», «вчера спал с 13 до 15».

Этот же парсер используется для голосового ввода (services/voice.py → текст → parse_message).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.core.timeutil import local_date, local_dt, to_local

AMBIGUOUS_WITHIN_H = 13  # «в 8» в 20:40 → 08:00 или 20:00? — переспросим
MAX_PAST_H = 30
FUTURE_TOLERANCE_MIN = 5


@dataclass
class ParsedEvent:
    action: str  # fell | woke | slept | settle | woke_short
    at: datetime | None = None
    start: datetime | None = None
    end: datetime | None = None
    kind_hint: str | None = None  # night | day
    # Неоднозначность: варианты (для at — datetime, для slept — (start, end))
    options: list = field(default_factory=list)
    raw: str = ""

    @property
    def ambiguous(self) -> bool:
        return bool(self.options)


_VERBS = [
    ("woke_short", re.compile(r"\bпросыпал\w*|\bпроснул\w*\s+на\s+(пару|пять|несколько|\d+)\s+мин\w*")),
    ("settle", re.compile(r"\b(начал\w*\s+|начинаем\s+)?уклад\w*")),
    ("fell", re.compile(r"\b(снова\s+|опять\s+)?(уснул\w*|заснул\w*|засыпа\w*|вырубил\w*|отключил\w*|уложил\w*)|"
                        r"\bлег\w*\s+спать")),
    ("woke", re.compile(r"\b(проснул\w*|встал\w*|пробудил\w*|разбудил\w*|подъем)")),
    ("slept", re.compile(r"\b(спал\w*|поспал\w*|сон|дремал\w*)\b")),
]

_WORD_NUM = {
    "одну": 1, "одна": 1, "один": 1, "минуту": 1, "две": 2, "два": 2, "пару": 2, "три": 3, "четыре": 4, "пять": 5,
    "десять": 10, "пятнадцать": 15, "двадцать": 20, "тридцать": 30, "сорок": 40,
}

_REL_RE = re.compile(
    r"(?:(?P<h>\d+(?:[.,]\d+)?)\s*(?:ч|час\w*)\.?\s*)?"
    r"(?:(?P<m>\d+)\s*(?:м|мин\w*)\.?\s*)?назад"
)
_REL_WORDS = [
    (re.compile(r"полтора\s+часа\s+назад"), 90),
    (re.compile(r"полчаса\s+назад"), 30),
    (re.compile(r"(?<!\d\s)час\s+назад"), 60),
    (re.compile(r"(?P<w>одну|минуту|две|пару|три|четыре|пять|десять|пятнадцать|двадцать|тридцать|сорок)\s*"
                r"(?:минут\w*)?\s+назад"), None),
    (re.compile(r"\b(только\s+что|сейчас)\b"), 0),
]
_ABS_RE = re.compile(
    r"(?:(?P<prep>\bв|\bс|\bдо|\bпо|\bот|\bоколо|\bк)\s*)?"
    r"(?P<h>\d{1,2})(?:\s*[:.\-ч]\s*(?P<m>\d{2}))?"
    r"(?:\s*(?P<per>утра|дня|вечера|ночи))?\b"
)
_RANGE_RE = re.compile(
    r"(?:с|от)\s*(?P<a>\d{1,2}(?:\s*[:.]\s*\d{2})?(?:\s*(?:утра|дня|вечера|ночи))?)\s*"
    r"(?:до|по|-|–|—)\s*(?P<b>\d{1,2}(?:\s*[:.]\s*\d{2})?(?:\s*(?:утра|дня|вечера|ночи))?)"
)
_DASH_RANGE_RE = re.compile(
    r"(?P<a>\d{1,2}\s*[:.]\s*\d{2}|\d{1,2})\s*(?:-|–|—)\s*(?P<b>\d{1,2}\s*[:.]\s*\d{2}|\d{1,2})"
)


def _normalize(text: str) -> str:
    t = text.lower().replace("ё", "е").strip()
    t = re.sub(r"[!?]+", " ", t)
    return re.sub(r"\s+", " ", t)


def _relative_minutes(t: str) -> int | None:
    for rx, val in _REL_WORDS:
        m = rx.search(t)
        if m:
            if val is None:
                return _WORD_NUM.get(m.group("w"), 1)
            return val
    m = _REL_RE.search(t)
    if m and (m.group("h") or m.group("m")):
        hours = float(m.group("h").replace(",", ".")) if m.group("h") else 0.0
        mins = int(m.group("m")) if m.group("m") else 0
        return int(round(hours * 60)) + mins
    return None


def _hour_candidates(h: int, per: str | None) -> list[int]:
    if per == "утра":
        return [0 if h == 12 else h]
    if per == "дня":
        return [h if h == 12 else h + 12 if h < 12 else h]
    if per == "вечера":
        return [h + 12 if h < 12 else h]
    if per == "ночи":
        if h == 12:
            return [0]
        return [h] if h < 6 else [h + 12 if h < 12 else h]
    if h == 0 or h >= 13:
        return [h % 24]
    if h == 12:
        return [12, 0]
    return [h, h + 12]


def _clock_parts(s: str) -> tuple[int, int, str | None] | None:
    m = re.match(r"\s*(\d{1,2})(?:\s*[:.\-ч]\s*(\d{2}))?\s*(утра|дня|вечера|ночи)?\s*$", s)
    if not m:
        return None
    h, mm = int(m.group(1)), int(m.group(2) or 0)
    if h > 24 or mm > 59:
        return None
    return h % 24 if h == 24 else h, mm, m.group(3)


def _recent_occurrences(hours: list[int], minute: int, now: datetime, tzname: str, yesterday: bool) -> list[datetime]:
    today = local_date(now, tzname)
    out = []
    for h in hours:
        for back in range(0, 3):
            d = today - timedelta(days=back)
            cand = local_dt(d, h * 60 + minute, tzname)
            if cand <= now + timedelta(minutes=FUTURE_TOLERANCE_MIN):
                if yesterday and local_date(cand, tzname) == today:
                    continue
                out.append(min(cand, now))
                break
    # «вчера» может быть до 48 ч назад (вчера 00:00, сказанное сегодня в 23:59)
    limit = timedelta(hours=48 if yesterday else MAX_PAST_H)
    out = [c for c in out if (now - c) <= limit]
    return sorted(set(out), reverse=True)


def _resolve_single(cands: list[datetime], now: datetime) -> tuple[datetime | None, list[datetime]]:
    if not cands:
        return None, []
    close = [c for c in cands if now - c <= timedelta(hours=AMBIGUOUS_WITHIN_H)]
    if len(close) >= 2:
        return None, close
    return (close[0] if close else cands[0]), []


def _parse_point(t: str, now: datetime, tzname: str, yesterday: bool) -> tuple[datetime | None, list[datetime]]:
    rel = _relative_minutes(t)
    if rel is not None:
        return now - timedelta(minutes=rel), []
    for m in _ABS_RE.finditer(t):
        h = int(m.group("h"))
        mm = int(m.group("m") or 0)
        has_marker = m.group("prep") or m.group("m") or m.group("per")
        if not has_marker or h > 24 or mm > 59:
            continue
        hours = _hour_candidates(h % 24, m.group("per"))
        return _resolve_single(_recent_occurrences(hours, mm, now, tzname, yesterday), now)
    return None, []


def _parse_range(t: str, now: datetime, tzname: str, yesterday: bool):
    m = _RANGE_RE.search(t) or _DASH_RANGE_RE.search(t)
    if not m:
        return None
    a, b = _clock_parts(m.group("a")), _clock_parts(m.group("b"))
    if not a or not b:
        return None
    # период «дня/вечера» у конца распространяем на начало: «с 1 до 3 дня»
    a_per = a[2] or (b[2] if b[2] in ("дня", "вечера") else None)
    starts = _recent_occurrences(_hour_candidates(a[0], a_per), a[1], now, tzname, yesterday)
    # конец ищем после каждого кандидата начала (в т.ч. через полночь)
    pairs = []
    for s in starts:
        sd = local_date(s, tzname)
        for eh in _hour_candidates(b[0], b[2]):
            e = local_dt(sd, eh * 60 + b[1], tzname)
            if e <= s:
                e = local_dt(sd, eh * 60 + b[1] + 1440, tzname)
            dur = (e - s).total_seconds() / 60
            if dur <= 14 * 60 and e <= now + timedelta(minutes=FUTURE_TOLERANCE_MIN):
                pairs.append((s, min(e, now), dur))
    if not pairs:
        return None
    min_dur = min(p[2] for p in pairs)
    best = [p for p in pairs if abs(p[2] - min_dur) < 1]
    best.sort(key=lambda p: p[1], reverse=True)
    close = [p for p in best if now - p[1] <= timedelta(hours=AMBIGUOUS_WITHIN_H)]
    if len(close) >= 2:
        return None, None, [(p[0], p[1]) for p in close]
    p = (close or best)[0]
    return p[0], p[1], []


def parse_line(line: str, now: datetime, tzname: str) -> ParsedEvent | None:
    t = _normalize(line)
    if not t:
        return None
    action = None
    for name, rx in _VERBS:
        if rx.search(t):
            action = name
            break
    if action is None:
        return None
    yesterday = "вчера" in t
    kind_hint = "night" if re.search(r"на\s+ночь|ночн", t) else ("day" if re.search(r"дневн|днем", t) else None)
    ev = ParsedEvent(action=action, raw=line.strip(), kind_hint=kind_hint)

    if action == "slept":
        rng = _parse_range(t, now, tzname, yesterday)
        if rng is None:
            # «спал 40 минут» — заканчивая сейчас
            dur = re.search(r"(?:(\d+(?:[.,]\d+)?)\s*(?:ч|час\w*))?\s*(?:(\d+)\s*(?:м|мин\w*))?", t)
            hours = minutes = 0.0
            for m in re.finditer(r"(\d+(?:[.,]\d+)?)\s*(ч|час\w*|м|мин\w*)", t):
                val = float(m.group(1).replace(",", "."))
                if m.group(2).startswith(("ч", "час")):
                    hours += val
                else:
                    minutes += val
            total = hours * 60 + minutes
            if total <= 0 or dur is None:
                return None
            ev.end = now
            ev.start = now - timedelta(minutes=total)
            return ev
        start, end, options = rng
        ev.start, ev.end, ev.options = start, end, options
        return ev

    if action == "woke_short":
        at, options = _parse_point(re.sub(r"на\s+(пару|пять|несколько|\d+)\s+мин\w*", " ", t), now, tzname, yesterday)
        ev.at = at or (None if options else now)
        ev.options = options
        return ev

    at, options = _parse_point(t, now, tzname, yesterday)
    if at is None and not options:
        at = now  # «уснул» без времени — сейчас
    ev.at, ev.options = at, options
    return ev


def parse_message(text: str, now: datetime, tzname: str) -> list[ParsedEvent]:
    """Несколько строк (или через «;») — несколько событий. Нераспознанные строки пропускаются."""
    parts = [p for p in re.split(r"[\n;]+", text) if p.strip()]
    out = []
    for p in parts:
        ev = parse_line(p, now, tzname)
        if ev is not None:
            out.append(ev)
    return out


def parse_time_only(text: str, now: datetime, tzname: str) -> tuple[datetime | None, list[datetime]]:
    """Для «Своё время»: «14:20», «в 9», «10 минут назад»."""
    t = _normalize(text)
    parts = _clock_parts(t)
    if parts and not _relative_minutes(t):
        h, mm, per = parts
        return _resolve_single(_recent_occurrences(_hour_candidates(h, per), mm, now, tzname, False), now)
    return _parse_point(t if "назад" in t else f"в {t}", now, tzname, "вчера" in t)


def describe(dt: datetime, tzname: str, now: datetime) -> str:
    loc = to_local(dt, tzname)
    s = loc.strftime("%H:%M")
    if local_date(dt, tzname) != local_date(now, tzname):
        s += " (вчера)" if (local_date(now, tzname) - local_date(dt, tzname)).days == 1 else loc.strftime(" (%d.%m)")
    return s
