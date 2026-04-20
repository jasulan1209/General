from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.repositories.user_repository import UserRepository
from config import settings

router = Router()

PREMIUM_TIERS = {
    "basic": {
        "name": "⭐ Basic",
        "price": "$2.99/мес",
        "features": [
            "Приоритет в очереди поиска",
            "Отключение антиспам-фильтра",
            "Отправка ссылок в чате",
            "Значок ⭐ в профиле",
        ],
    },
    "plus": {
        "name": "🌟 Plus",
        "price": "$5.99/мес",
        "features": [
            "Всё из Basic",
            "Расширенные фильтры поиска (интересы)",
            "История последних 10 чатов",
            "Смена никнейма раз в день",
        ],
    },
    "vip": {
        "name": "💎 VIP",
        "price": "$9.99/мес",
        "features": [
            "Всё из Plus",
            "Первый в очереди всегда",
            "Техподдержка без очереди",
            "Эксклюзивный значок 💎",
            "Доступ к бета-функциям",
        ],
    },
}


@router.message(Command("premium"))
async def handle_premium_info(message: Message, session: AsyncSession) -> None:
    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)

    if user and user.is_premium:
        tier = PREMIUM_TIERS.get(user.premium_tier or "basic")
        tier_name = tier["name"] if tier else "⭐ Premium"
        until = user.premium_until.strftime("%d.%m.%Y") if user.premium_until else "∞"
        await message.answer(
            f"💎 У тебя активен {tier_name}\n"
            f"Действует до: {until}\n\n"
            "Хочешь улучшить? Напиши /upgrade"
        )
        return

    lines = ["💎 <b>Премиум подписка</b>\n"]
    for key, tier in PREMIUM_TIERS.items():
        feats = "\n".join(f"  • {f}" for f in tier["features"])
        lines.append(f"{tier['name']} — {tier['price']}\n{feats}\n")

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⭐ Basic — $2.99", callback_data="buy_premium:basic")],
        [InlineKeyboardButton(text="🌟 Plus — $5.99",  callback_data="buy_premium:plus")],
        [InlineKeyboardButton(text="💎 VIP — $9.99",   callback_data="buy_premium:vip")],
    ])
    await message.answer("\n".join(lines), reply_markup=kb)


@router.message(Command("rules"))
async def handle_rules(message: Message) -> None:
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="📋 Читать правила", url=settings.rules_url)
    ]])
    await message.answer(
        "📋 <b>Правила проекта</b>\n\n"
        "Нажми кнопку ниже чтобы ознакомиться с правилами.\n\n"
        "Нарушение правил = бан без предупреждения.",
        reply_markup=kb,
    )


@router.message(Command("support"))
async def handle_support(message: Message, session: AsyncSession) -> None:
    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)
    if not user:
        await message.answer("Сначала напиши /start.")
        return

    await message.answer(
        "🎫 <b>Техподдержка</b>\n\n"
        "Опиши свою проблему одним сообщением — мы создадим тикет.\n\n"
        "Напиши /ticket <текст проблемы>\n"
        "Пример: /ticket Не могу найти собеседника уже 30 минут"
    )


@router.message(Command("ticket"))
async def handle_create_ticket(message: Message, session: AsyncSession) -> None:
    from app.database.models import Ticket
    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)
    if not user:
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2 or not args[1].strip():
        await message.answer("Напиши проблему после команды.\nПример: /ticket Не работает поиск")
        return

    subject = args[1].strip()[:256]
    ticket = Ticket(user_id=user.id, subject=subject)
    session.add(ticket)
    await session.flush()

    await message.answer(
        f"✅ Тикет #{ticket.id} создан.\n"
        f"Тема: {subject}\n\n"
        "Мы ответим в ближайшее время."
    )
