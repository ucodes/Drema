from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from app.config import settings

_bot: Bot | None = None


def get_bot() -> Bot:
    """Один экземпляр Bot на процесс (используется и ботом, и API для уведомлений)."""
    global _bot
    if _bot is None:
        _bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    return _bot
