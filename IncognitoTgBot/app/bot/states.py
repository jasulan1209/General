from aiogram.fsm.state import State, StatesGroup


class OnboardingStates(StatesGroup):
    waiting_gender = State()
    waiting_age = State()
    waiting_interests = State()
    waiting_preferred_gender = State()


class SearchFilterStates(StatesGroup):
    waiting_preferred_gender = State()
    waiting_preferred_age = State()
