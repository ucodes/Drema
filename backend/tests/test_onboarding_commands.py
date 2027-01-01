"""Команды посреди онбординга: не молчим и не принимаем «/settings» за имя малыша.

Диспетчер настоящий (роутеры онбординга, оплаты и настроек), вместо Telegram — фейковая сессия,
которая запоминает отправленные сообщения. База данных не нужна: проверяются только ветки без неё.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import GetMe, SendMessage
from aiogram.types import Chat, Message, Update, User

from app.bot.handlers import onboarding, payments, settings as settings_h
from app.bot.states import Onboarding

USER_ID = 5
TOKEN = "123456:" + "A" * 35


class FakeSession(BaseSession):
    """Вместо HTTP-запросов к Telegram: записываем исходящие сообщения."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[str] = []

    async def close(self) -> None:  # pragma: no cover
        return None

    async def stream_content(self, *args, **kwargs):  # pragma: no cover
        yield b""

    async def make_request(self, bot, method, timeout=None):
        if isinstance(method, GetMe):
            return User(id=99, is_bot=True, first_name="Drema", username="drema_test_bot")
        if isinstance(method, SendMessage):
            self.sent.append(method.text)
            return Message(message_id=len(self.sent), date=datetime.now(timezone.utc),
                           chat=Chat(id=USER_ID, type="private"), text=method.text)
        raise AssertionError(f"unexpected Telegram call: {type(method).__name__}")


@pytest.fixture
def env():
    session = FakeSession()
    bot = Bot(TOKEN, session=session)
    dp = Dispatcher(storage=MemoryStorage())
    routers = (onboarding.router, payments.router, settings_h.router)
    dp.include_routers(*routers)
    state = FSMContext(storage=dp.storage, key=StorageKey(bot_id=bot.id, chat_id=USER_ID, user_id=USER_ID))
    yield bot, dp, session, state
    # Роутеры — объекты уровня модуля, а aiogram разрешает подключить роутер только к одному диспетчеру.
    for r in routers:
        r._parent_router = None


async def say(bot: Bot, dp: Dispatcher, text: str) -> None:
    msg = Message(message_id=10, date=datetime.now(timezone.utc), chat=Chat(id=USER_ID, type="private"),
                  from_user=User(id=USER_ID, is_bot=False, first_name="Тест"), text=text)
    await dp.feed_update(bot, Update(update_id=1, message=msg))


async def test_command_during_name_step_gets_a_hint_and_keeps_state(env):
    bot, dp, session, state = env
    await state.set_state(Onboarding.name)
    await say(bot, dp, "/settings")
    assert len(session.sent) == 1 and "/start" in session.sent[0]
    assert await state.get_state() == Onboarding.name.state
    assert "name" not in await state.get_data()


@pytest.mark.parametrize("step", [Onboarding.birth, Onboarding.city, Onboarding.bedtime_custom, Onboarding.wake_custom])
async def test_command_is_not_taken_as_an_answer_on_text_steps(env, step):
    bot, dp, session, state = env
    await state.set_state(step)
    await say(bot, dp, "/stats")
    assert len(session.sent) == 1 and "закончим знакомство" in session.sent[0]
    assert await state.get_state() == step.state


async def test_plain_name_still_moves_on_to_gender(env):
    bot, dp, session, state = env
    await state.set_state(Onboarding.name)
    await say(bot, dp, "анна")
    assert await state.get_state() == Onboarding.gender.state
    assert (await state.get_data())["name"] == "Анна"


@pytest.mark.parametrize("command", ["/help", "/paysupport"])
async def test_help_and_paysupport_work_during_onboarding(env, command):
    bot, dp, session, state = env
    await state.set_state(Onboarding.city)
    await say(bot, dp, command)
    assert len(session.sent) == 1 and "закончим знакомство" not in session.sent[0]
    assert await state.get_state() == Onboarding.city.state


async def test_no_hint_outside_onboarding(env):
    bot, dp, session, state = env
    await say(bot, dp, "/help")
    assert len(session.sent) == 1 and "закончим знакомство" not in session.sent[0]
