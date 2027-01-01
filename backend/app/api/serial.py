"""Сериализация моделей для API."""
from __future__ import annotations

from datetime import date, datetime

from app.core.norms import format_age
from app.core.timeutil import local_date, utcnow
from app.models import CareEvent, Child, GrowthRecord, Note, SleepSession, SpecialDay


def iso(dt: datetime | date | None) -> str | None:
    return dt.isoformat() if dt else None


def child_dict(c: Child, role: str | None = None) -> dict:
    today = local_date(utcnow(), c.timezone)
    return {
        "id": c.id, "name": c.name, "gender": c.gender, "birth_date": iso(c.birth_date), "due_date": iso(c.due_date),
        "timezone": c.timezone, "city": c.city, "goals": c.goals or [],
        "bedtime_from": c.bedtime_from, "bedtime_to": c.bedtime_to, "wake_from": c.wake_from, "wake_to": c.wake_to,
        "regime": c.regime or {}, "age_text": format_age(c.birth_date, today),
        "photo_v": c.photo_path,  # новое имя файла при каждой замене
        "role": role, "created_by_id": c.created_by_id,
    }


def sleep_dict(s: SleepSession) -> dict:
    return {
        "id": s.id, "kind": s.kind, "start": iso(s.start_at), "end": iso(s.end_at), "settle_start": iso(s.settle_start_at),
        "source": s.source,
        "wakings": [{"id": w.id, "start": iso(w.start_at), "end": iso(w.end_at), "short": w.short} for w in s.wakings],
    }


def care_dict(e: CareEvent) -> dict:
    return {"id": e.id, "type": e.type, "start": iso(e.start_at), "end": iso(e.end_at), "amount_ml": e.amount_ml,
            "note": e.note, "data": e.data or {}}


def growth_dict(g: GrowthRecord) -> dict:
    return {"id": g.id, "date": iso(g.measured_on), "height_cm": g.height_cm, "weight_kg": g.weight_kg,
            "head_cm": g.head_cm}


def note_dict(n: Note) -> dict:
    return {"id": n.id, "date": iso(n.on_date), "kind": n.kind, "text": n.text}


def special_dict(s: SpecialDay) -> dict:
    return {"id": s.id, "date": iso(s.on_date), "kind": s.kind, "note": s.note}
