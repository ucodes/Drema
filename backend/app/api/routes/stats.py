"""Вкладка «Статистика», дневник недели, PDF."""
from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote

from aiogram.types import BufferedInputFile
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy import select

from app.api.deps import Access, child_access
from app.api.serial import care_dict, sleep_dict
from app.core.stats import weekly_stats
from app.core.timeutil import local_date, local_dt, utcnow
from app.models import CareEvent
from app.services import sleep_service as svc
from app.services.pdf import build_report_data, render_pdf

router = APIRouter(prefix="/api/children/{child_id}", tags=["stats"])


@router.get("/stats")
async def stats(days: int = 7, acc: Access = Depends(child_access)) -> dict:
    await acc.require_premium()
    days = max(3, min(days, 31))
    ctx = await svc.build_context(acc.session, acc.child, days_back=max(days, 14) + 2)
    data = weekly_stats(ctx.sleeps, ctx.tz, ctx.now, ctx.norm, days_back=days)
    data["timezone"] = ctx.tz
    data["disclaimer"] = "Это ориентир, а не медицинская рекомендация."
    return data


@router.get("/diary")
async def diary(days: int = 7, acc: Access = Depends(child_access)) -> list[dict]:
    """Дневник недели (детализация): события по календарным дням."""
    await acc.require_premium()
    tzname = acc.child.timezone
    today = local_date(utcnow(), tzname)
    start = local_dt(today - timedelta(days=days - 1), 0, tzname)
    sleeps = await svc.load_sleeps(acc.session, acc.child.id, start - timedelta(hours=14))
    care = (await acc.session.execute(
        select(CareEvent).where(CareEvent.child_id == acc.child.id, CareEvent.start_at >= start)
        .order_by(CareEvent.start_at))).scalars().all()
    out = []
    for i in range(days):
        d = today - timedelta(days=i)
        a, b = local_dt(d, 0, tzname), local_dt(d, 1440, tzname)
        out.append({
            "date": d.isoformat(),
            "sleeps": [sleep_dict(x) for x in sleeps if x.start_at and a <= x.start_at < b],
            "care": [care_dict(c) for c in care if a <= c.start_at < b],
        })
    return out


async def _pdf(acc: Access) -> tuple[bytes, str]:
    await acc.require_premium()
    data = await build_report_data(acc.session, acc.child, days=30)
    try:
        pdf = await run_in_threadpool(render_pdf, data)
    except OSError as e:  # нет системных библиотек Pango/GObject (локально на Windows); в Docker-образе они есть
        raise HTTPException(503, "PDF сейчас недоступен на сервере — попробуйте позже.") from e
    name = f"drema_{(acc.child.name or 'malysh').lower()}_{data['period_end']}.pdf"
    return pdf, name


@router.get("/export/pdf")
async def export_pdf(acc: Access = Depends(child_access)) -> Response:
    pdf, name = await _pdf(acc)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename=\"drema_report.pdf\"; filename*=UTF-8''{quote(name)}"})


@router.post("/export/pdf/send")
async def send_pdf(acc: Access = Depends(child_access)) -> dict:
    """В Telegram WebView скачивание ненадёжно — бот присылает файл в чат."""
    pdf, name = await _pdf(acc)
    from app.bot.instance import get_bot

    try:
        await get_bot().send_document(acc.user.id, BufferedInputFile(pdf, filename=name),
                                      caption="📄 Дневник за 30 дней: сон, кормления, подгузники, рост, прикорм, "
                                              "зубки, купание.")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, "Не удалось отправить файл в чат. Откройте бота и нажмите /start.") from e
    return {"sent": True}
