from aiogram.fsm.state import State, StatesGroup


class Onboarding(StatesGroup):
    name = State()
    gender = State()
    birth = State()
    goals = State()
    city = State()
    bedtime = State()
    bedtime_custom = State()
    wake = State()
    wake_custom = State()


class Input(StatesGroup):
    own_time = State()
