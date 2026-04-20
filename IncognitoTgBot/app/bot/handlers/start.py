from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.main import (
    gender_keyboard, interests_keyboard, main_menu,
    preferred_gender_keyboard, skip_keyboard,
)
from app.bot.services.user_service import UserService
from app.bot.states import OnboardingStates
from app.database.repositories.user_repository import UserRepository

router = Router()
_INTERESTS_KEY = "selected_interests"


@router.message(CommandStart())
async def handle_start(message: Message, session: AsyncSession, state: FSMContext) -> None:
    service = UserService(session)
    user, created = await service.get_or_create_user(message.from_user.id, message.from_user.full_name)

    if not created and user.gender is not None:
        await state.clear()
        await message.answer(
            f"👋 С возвращением, <b>{user.nickname}</b>!\n🆔 Твой ID: <code>{user.internal_id}</code>",
            reply_markup=main_menu(),
        )
        return

    await state.set_state(OnboardingStates.waiting_gender)
    await message.answer(
        f"👋 Привет, <b>{user.nickname}</b>!\n🆔 Твой ID: <code>{user.internal_id}</code>\n\n"
        "Давай настроим профиль. Укажи свой пол:",
        reply_markup=gender_keyboard(),
    )


@router.callback_query(OnboardingStates.waiting_gender, F.data.startswith("gender:"))
async def handle_gender(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    gender = callback.data.split(":")[1]
    user = await UserRepository(session).get_by_telegram_id(callback.from_user.id)
    if user:
        await UserRepository(session).update_profile(user, gender=gender)
    await state.update_data(gender=gender)
    await state.set_state(OnboardingStates.waiting_age)
    await callback.message.edit_text(
        "Сколько тебе лет? Напиши число (например: <b>21</b>)\nили пропусти:",
        reply_markup=skip_keyboard("skip_age"),
    )
    await callback.answer()


@router.callback_query(OnboardingStates.waiting_age, F.data == "skip_age")
async def handle_skip_age(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(**{_INTERESTS_KEY: []})
    await state.set_state(OnboardingStates.waiting_interests)
    await callback.message.edit_text("Выбери свои интересы:", reply_markup=interests_keyboard())
    await callback.answer()


@router.message(OnboardingStates.waiting_age)
async def handle_age(message: Message, state: FSMContext, session: AsyncSession) -> None:
    if not message.text or not message.text.isdigit() or not 13 <= int(message.text) <= 100:
        await message.answer("Введи возраст числом (13–100):")
        return
    age = int(message.text)
    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)
    if user:
        await UserRepository(session).update_profile(user, age=age)
    await state.update_data(age=age, **{_INTERESTS_KEY: []})
    await state.set_state(OnboardingStates.waiting_interests)
    await message.answer("Выбери свои интересы:", reply_markup=interests_keyboard())


@router.callback_query(OnboardingStates.waiting_interests, F.data.startswith("interest:"))
async def handle_interest(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    key = callback.data.split(":")[1]
    data = await state.get_data()
    selected: list[str] = data.get(_INTERESTS_KEY, [])

    if key == "done":
        user = await UserRepository(session).get_by_telegram_id(callback.from_user.id)
        if user:
            await UserRepository(session).update_profile(user, interests=",".join(selected))
        await state.set_state(OnboardingStates.waiting_preferred_gender)
        await callback.message.edit_text("Кого ищешь?", reply_markup=preferred_gender_keyboard())
        await callback.answer()
        return

    if key in selected:
        selected.remove(key)
    else:
        selected.append(key)
    await state.update_data(**{_INTERESTS_KEY: selected})
    await callback.message.edit_reply_markup(reply_markup=interests_keyboard(selected))
    await callback.answer()


@router.callback_query(OnboardingStates.waiting_preferred_gender, F.data.startswith("pref_gender:"))
async def handle_preferred_gender(callback: CallbackQuery, state: FSMContext, session: AsyncSession) -> None:
    pref = callback.data.split(":")[1]
    user = await UserRepository(session).get_by_telegram_id(callback.from_user.id)
    if user:
        await UserRepository(session).update_profile(user, preferred_gender=pref, status="idle")
    await state.clear()
    await callback.message.delete()
    await callback.message.answer("✅ Профиль готов! Теперь ты можешь найти собеседника.", reply_markup=main_menu())
    await callback.answer()
