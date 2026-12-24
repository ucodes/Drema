"""Чистые доменные структуры (без БД) — на них работают все расчёты."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from app.core.timeutil import minutes_between

SHORT_WAKING_MIN = 3


@dataclass
class Waking:
    start: datetime
    end: datetime | None = None
    short: bool = False
    id: int | None = None

    def minutes(self, now: datetime | None = None) -> float:
        end = self.end or now
        if end is None:
            return 0.0
        return max(0.0, minutes_between(self.start, end))


@dataclass
class Sleep:
    start: datetime | None
    end: datetime | None = None
    kind: str = "day"  # day | night | evening
    settle_start: datetime | None = None
    wakings: list[Waking] = field(default_factory=list)
    id: int | None = None

    @property
    def is_night(self) -> bool:
        return self.kind == "night"

    @property
    def is_open(self) -> bool:
        return self.start is not None and self.end is None

    @property
    def is_settling(self) -> bool:
        return self.start is None and self.settle_start is not None

    def gross_minutes(self, now: datetime | None = None) -> float:
        if self.start is None:
            return 0.0
        end = self.end or now
        if end is None:
            return 0.0
        return max(0.0, minutes_between(self.start, end))

    def awake_inside_minutes(self, now: datetime | None = None) -> float:
        end = self.end or now
        total = 0.0
        for w in self.wakings:
            w_end = w.end or end
            if w_end is None:
                continue
            total += max(0.0, minutes_between(w.start, w_end))
        return total

    def net_minutes(self, now: datetime | None = None) -> float:
        """Сон без ночных пробуждений."""
        return max(0.0, self.gross_minutes(now) - self.awake_inside_minutes(now))

    def settle_minutes(self) -> float | None:
        if self.settle_start is None or self.start is None:
            return None
        return max(0.0, minutes_between(self.settle_start, self.start))

    def open_waking(self) -> Waking | None:
        for w in self.wakings:
            if w.end is None:
                return w
        return None

    def stretches(self, now: datetime | None = None) -> list[float]:
        """Куски сна подряд между пробуждениями (минуты)."""
        if self.start is None:
            return []
        end = self.end or now
        if end is None:
            return []
        pieces: list[float] = []
        cursor = self.start
        for w in sorted(self.wakings, key=lambda x: x.start):
            if w.start > cursor:
                pieces.append(minutes_between(cursor, w.start))
            cursor = max(cursor, w.end or end)
        if end > cursor:
            pieces.append(minutes_between(cursor, end))
        return pieces


@dataclass
class ChildProfile:
    """Всё, что нужно расчётам о ребёнке."""

    birth_date: date | None
    tz: str = "Europe/Moscow"
    due_date: date | None = None
    gender: str | None = None
    name: str | None = None
    bedtime_from: int | None = None
    bedtime_to: int | None = None
    wake_from: int | None = None
    wake_to: int | None = None
    regime: dict = field(default_factory=dict)
    tracking_days: int = 0  # сколько дней ведётся дневник
