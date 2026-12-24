"""Точка входа бота: polling + планировщик фоновых задач."""
from __future__ import annotations

import asyncio
import logging

from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, MenuButtonWebApp, WebAppInfo

from app.bot.handlers import family, onboarding, payments, settings as settings_h, sleep, text_input
from app.bot.instance import get_bot
from app.bot.scheduler import create_scheduler
from app.config import settings

log = logging.getLogger(__name__)


def build_dispatcher() -> Dispatcher:
    # MemoryStorage: состояния онбординга теряются при перезапуске (см. DECISIONS.md). Замена — RedisStorage.
    dp = Dispatcher(storage=MemoryStorage())
    # Порядок важен: текстовый парсер — последним.
    dp.include_routers(onboarding.router, payments.router, family.router, settings_h.router, sleep.router,
                       text_input.router)
    return dp


async def setup_bot_ui() -> None:
    bot = get_bot()
    await bot.set_my_commands([
        BotCommand(command="start", description="Начать / перезапустить"),
        BotCommand(command="stats", description="Статистика"),
        BotCommand(command="child", description="Сменить ребёнка"),
        BotCommand(command="family", description="Семья"),
        BotCommand(command="settings", description="Настройки"),
        BotCommand(command="pay", description="Тарифы и оплата"),
        BotCommand(command="help", description="Что умеет бот"),
    ])
    if settings.webapp_is_https:
        await bot.set_chat_menu_button(menu_button=MenuButtonWebApp(text="Дрёма", web_app=WebAppInfo(url=settings.webapp_url)))


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    bot = get_bot()
    dp = build_dispatcher()
    try:
        await setup_bot_ui()
    except Exception:  # noqa: BLE001
        log.exception("bot UI setup failed (check BOT_TOKEN)")
    scheduler = create_scheduler()
    scheduler.start()
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        scheduler.shutdown(wait=False)
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
