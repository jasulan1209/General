from aiogram import F, Router
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.main import BTN_FILTERS, BTN_PROFILE, main_menu
from app.database.repositories.user_repository import UserRepository

router = Router()

_GENDER_LABELS = {"male": "👨 Мужской", "female": "👩 Женский", "any": "🌍 Любой"}
_PREF_LABELS = {"male": "👨 Парни", "female": "👩 Девушки", "any": "🌍 Все равно"}


@router.message(F.text == BTN_PROFILE)
async def handle_profile(message: Message, session: AsyncSession) -> None:
    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)
    if not user:
        await message.answer("Сначала напиши /start.")
        return

    gender = _GENDER_LABELS.get(user.gender or "any", "—")
    pref = _PREF_LABELS.get(user.preferred_gender or "any", "—")
    age = str(user.age) if user.age else "не указан"
    interests = ", ".join(user.interests_list) if user.interests_list else "не указаны"
    premium = "⭐ Премиум" if user.is_premium else "Нет"

    age_pref = ""
    if user.preferred_age_min or user.preferred_age_max:
        lo = user.preferred_age_min or "—"
        hi = user.preferred_age_max or "—"
        age_pref = f"\n🎂 Предпочтение по возрасту: {lo}–{hi}"

    text = (
        f"👤 <b>Твой профиль</b>\n\n"
        f"🆔 ID: <code>{user.internal_id}</code>\n"
        f"📛 Ник: {user.nickname}\n"
        f"⚥ Пол: {gender}\n"
        f"🎂 Возраст: {age}\n"
        f"❤️ Интересы: {interests}\n\n"
        f"🔍 <b>Фильтры поиска</b>\n"
        f"👥 Ищу: {pref}"
        f"{age_pref}\n\n"
        f"💎 Статус: {premium}"
    )
    await message.answer(text, reply_markup=main_menu())


@router.message(F.text == BTN_FILTERS)
async def handle_filters(message: Message, session: AsyncSession) -> None:
    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)
    if not user:
        return
    pref = _PREF_LABELS.get(user.preferred_gender or "any", "—")
    age_lo = user.preferred_age_min or "—"
    age_hi = user.preferred_age_max or "—"

    await message.answer(
        f"⚙️ <b>Текущие фильтры</b>\n\n"
        f"👥 Ищу: {pref}\n"
        f"🎂 Возраст: {age_lo}–{age_hi}\n\n"
        "Чтобы изменить фильтры — напиши /settings",
    )
