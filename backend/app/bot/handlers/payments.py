"""Оплата Telegram Stars (XTR) — разовые платежи, без автосписаний."""
from __future__ import annotations

import logging

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from app.bot.instance import get_bot
from app.db import session_scope
from app.services.accounts import get_or_create_user
from app.services.subscription import extend, plans

router = Router(name="payments")
log = logging.getLogger(__name__)


async def send_invoice(chat_id: int, user_id: int, plan: str) -> None:
    p = plans()[plan]
    await get_bot().send_invoice(
        chat_id=chat_id,
        title=p["title"],
        description=f"Все функции Дрёмы на {p['days']} дней. Без автосписаний.",
        payload=f"sub:{plan}:{user_id}",
        currency="XTR",
        prices=[LabeledPrice(label=p["title"], amount=p["stars"])],
        provider_token="",
    )


async def create_invoice_link(user_id: int, plan: str) -> str:
    """Для Mini App: WebApp.openInvoice(link)."""
    p = plans()[plan]
    return await get_bot().create_invoice_link(
        title=p["title"], description=f"Все функции Дрёмы на {p['days']} дней. Без автосписаний.",
        payload=f"sub:{plan}:{user_id}", currency="XTR",
        prices=[LabeledPrice(label=p["title"], amount=p["stars"])], provider_token="",
    )


@router.callback_query(F.data.startswith("buy:"))
async def cb_buy(cq: CallbackQuery) -> None:
    plan = cq.data.split(":")[1]
    if plan not in plans():
        await cq.answer("Неизвестный тариф", show_alert=True)
        return
    await send_invoice(cq.message.chat.id, cq.from_user.id, plan)
    await cq.answer()


@router.pre_checkout_query()
async def on_pre_checkout(q: PreCheckoutQuery) -> None:
    parts = q.invoice_payload.split(":")
    ok = len(parts) == 3 and parts[0] == "sub" and parts[1] in plans() and q.currency == "XTR" \
        and q.total_amount == plans()[parts[1]]["stars"]
    await q.answer(ok=ok, error_message=None if ok else "Тариф изменился, попробуйте ещё раз.")


@router.message(F.successful_payment)
async def on_paid(message: Message) -> None:
    sp = message.successful_payment
    _, plan, user_id = sp.invoice_payload.split(":")
    p = plans()[plan]
    async with session_scope() as s:
        await get_or_create_user(s, int(user_id))
        sub = await extend(s, int(user_id), plan, p["days"], stars=sp.total_amount,
                           charge_id=sp.telegram_payment_charge_id)
    await message.answer(f"💛 Спасибо! Подписка активна до {sub.ends_at.strftime('%d.%m.%Y')}.")


@router.message(Command("paysupport"))
async def on_paysupport(message: Message) -> None:
    await message.answer("Вопросы по оплате: напишите нам сюда же в чат, начав сообщение со слова «Оплата». "
                         "Мы ответим в течение суток.")
