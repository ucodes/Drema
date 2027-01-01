"""Кормления: запись задним числом и подсчёт. Кормление двумя грудями хранится как две записи с общей меткой."""
from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

BREASTS = ("breast_left", "breast_right")
FEEDS = (*BREASTS, "bottle")


def breast_parts(start: datetime, left_min: int, right_min: int, last: str | None) -> list[tuple[str, datetime, datetime]]:
    """Записи (тип, начало, конец) подряд; грудь, которой закончили, идёт последней."""
    order = [("breast_left", left_min), ("breast_right", right_min)]
    if last == "left":
        order.reverse()
    parts = []
    for kind, minutes in order:
        if minutes > 0:
            end = start + timedelta(minutes=minutes)
            parts.append((kind, start, end))
            start = end
    return parts


def feed_key(row) -> object:
    """Одинаков у записей одного кормления."""
    return (row.data or {}).get("feed") or row.id


def count_feeds(rows: Iterable) -> int:
    return len({feed_key(r) for r in rows if r.type in FEEDS})
