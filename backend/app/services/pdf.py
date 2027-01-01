"""PDF-выгрузка за 30 дней (WeasyPrint + Jinja2)."""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.feeding import BREASTS, feed_key
from app.core.norms import disclaimer, format_age
from app.core.stats import build_days
from app.core.texts import child_name
from app.core.timeutil import fmt_dur, fmt_hm, local_date, local_dt, utcnow
from app.models import CareEvent, Child, GrowthRecord, Note, SpecialDay, Tooth
from app.services.sleep_service import build_context

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
_env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
_env.filters["dur"] = fmt_dur

CARE_LABELS = {"breast_left": "Грудь (левая)", "breast_right": "Грудь (правая)", "bottle": "Бутылочка",
               "solid": "Прикорм", "diaper_wet": "Подгузник: мокрый", "diaper_dirty": "Подгузник: грязный",
               "diaper_mixed": "Подгузник: смешанный", "walk": "Прогулка", "bath": "Купание"}


async def build_report_data(session: AsyncSession, child: Child, days: int = 30) -> dict:
    now = utcnow()
    tzname = child.timezone
    today = local_date(now, tzname)
    start_day = today - timedelta(days=days - 1)
    ctx = await build_context(session, child, now, days_back=days + 2)
    sleep_days = {d.date: d for d in build_days(ctx.sleeps, tzname, now)}
    start = local_dt(start_day, 0, tzname)
    care = (await session.execute(select(CareEvent).where(
        CareEvent.child_id == child.id, CareEvent.start_at >= start).order_by(CareEvent.start_at))).scalars().all()
    per_day: dict = defaultdict(lambda: defaultdict(int))
    solids = []
    feeds_seen = set()
    for c in care:
        d = local_date(c.start_at, tzname)
        if c.type in BREASTS:
            if feed_key(c) not in feeds_seen:  # две груди за одно кормление считаем один раз
                feeds_seen.add(feed_key(c))
                per_day[d]["breast"] += 1
        elif c.type == "bottle":
            per_day[d]["bottle"] += 1
            per_day[d]["ml"] += c.amount_ml or 0
        elif c.type == "solid":
            per_day[d]["solid"] += 1
            solids.append({"date": d, "time": fmt_hm(c.start_at, tzname), "food": (c.data or {}).get("food", ""),
                           "grams": (c.data or {}).get("grams"), "note": c.note})
        elif c.type.startswith("diaper"):
            per_day[d]["wet" if c.type == "diaper_wet" else "dirty"] += 1
            if c.type == "diaper_mixed":
                per_day[d]["wet"] += 1
        elif c.type == "bath":
            per_day[d]["bath"] += 1
        elif c.type == "walk" and c.end_at:
            per_day[d]["walk_min"] += int((c.end_at - c.start_at).total_seconds() // 60)

    rows = []
    for i in range(days):
        d = today - timedelta(days=i)
        sd = sleep_days.get(d)
        rows.append({
            "date": d, "wake": fmt_hm(sd.wake_at, tzname) if sd else "—",
            "bed": fmt_hm(sd.bedtime, tzname) if sd and sd.bedtime else "—",
            "night": fmt_dur(sd.night_sleep_min) if sd and sd.night_sleep_min else "—",
            "day": fmt_dur(sd.day_sleep_min) if sd else "—", "naps": sd.naps_count if sd else "—",
            "total": fmt_dur(sd.total_sleep_min) if sd and sd.total_sleep_min else "—",
            "wakings": sd.night_wakings if sd and sd.complete else "—",
            **{k: per_day[d].get(k, 0) for k in ("breast", "bottle", "ml", "solid", "wet", "dirty", "bath", "walk_min")},
        })
    growth = (await session.execute(select(GrowthRecord).where(GrowthRecord.child_id == child.id)
                                    .order_by(GrowthRecord.measured_on))).scalars().all()
    teeth = (await session.execute(select(Tooth).where(Tooth.child_id == child.id, Tooth.erupted_on.is_not(None))
                                   .order_by(Tooth.erupted_on))).scalars().all()
    special = (await session.execute(select(SpecialDay).where(SpecialDay.child_id == child.id,
                                                              SpecialDay.on_date >= start_day))).scalars().all()
    notes = (await session.execute(select(Note).where(Note.child_id == child.id, Note.on_date >= start_day)
                                   .order_by(Note.on_date))).scalars().all()
    complete = [sleep_days[r["date"]] for r in rows if r["date"] in sleep_days and sleep_days[r["date"]].complete]
    avg = (lambda xs: sum(xs) / len(xs) if xs else None)
    return {
        "child": child_name(child.name), "age": format_age(child.birth_date, today),
        "birth": child.birth_date.strftime("%d.%m.%Y") if child.birth_date else "—",
        "period_start": start_day.isoformat(), "period_end": today.isoformat(),
        "rows": rows, "growth": growth, "teeth": teeth, "special": special, "notes": notes, "solids": solids,
        "summary": {
            "total": fmt_dur(avg([d.total_sleep_min for d in complete])),
            "night": fmt_dur(avg([d.night_sleep_min for d in complete])),
            "day": fmt_dur(avg([d.day_sleep_min for d in complete])),
            "naps": f"{avg([d.naps_count for d in complete]):.1f}".replace(".", ",") if complete else "—",
        },
        "disclaimer": disclaimer(),
        "generated": fmt_hm(now, tzname) + " " + today.strftime("%d.%m.%Y"),
    }


def render_html(data: dict) -> str:
    return _env.get_template("report.html").render(**data)


def render_pdf(data: dict) -> bytes:
    from weasyprint import HTML  # тяжёлый импорт — лениво

    return HTML(string=render_html(data)).write_pdf()
