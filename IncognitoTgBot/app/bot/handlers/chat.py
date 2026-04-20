from aiogram import Bot, F, Router
from aiogram.types import Message
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.keyboards.main import (
    ALL_BTN_TEXTS, BTN_CANCEL_SEARCH, BTN_STOP, BTN_SEARCH,
    chat_menu, main_menu, searching_menu,
)
from app.bot.services.antispam import AntiSpamService
from app.bot.services.chat_service import ChatService
from app.database.repositories.user_repository import UserRepository
from app.matching.matcher import MatchmakingService

router = Router()


@router.message(F.text == BTN_SEARCH)
async def handle_start_search(message: Message, session: AsyncSession, redis: Redis) -> None:
    repo = UserRepository(session)
    user = await repo.get_by_telegram_id(message.from_user.id)
    if not user:
        await message.answer("Сначала напиши /start.")
        return
    if user.is_banned:
        await message.answer("🚫 Ты заблокирован.")
        return

    svc = MatchmakingService(redis, session)
    try:
        result = await svc.start_search(user.telegram_id)
    except RuntimeError as e:
        await message.answer(str(e))
        return

    if result:
        text = "✅ Собеседник найден! Можете общаться.\nНажми «Завершить чат» чтобы выйти."
        await message.answer(text, reply_markup=chat_menu())
        partner = await repo.get_by_telegram_id(result.user2_id)
        if partner:
            await message.bot.send_message(partner.telegram_id, text, reply_markup=chat_menu())
    else:
        await message.answer("🔍 Ищем собеседника...\nОжидай — тебя кто-то найдёт.", reply_markup=searching_menu())


@router.message(F.text == BTN_CANCEL_SEARCH)
async def handle_cancel_search(message: Message, session: AsyncSession, redis: Redis) -> None:
    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)
    if not user:
        return
    await MatchmakingService(redis, session).stop_search(user.telegram_id)
    await message.answer("Поиск отменён.", reply_markup=main_menu())


@router.message(F.text == BTN_STOP)
async def handle_end_chat(message: Message, session: AsyncSession, redis: Redis, bot: Bot) -> None:
    svc = ChatService(session, redis, bot)
    affected = await svc.end_chat(message.from_user.id)
    text = "💬 Чат завершён. Нажми «Найти собеседника» чтобы начать снова."
    for tg_id in affected:
        await bot.send_message(tg_id, text, reply_markup=main_menu())


@router.message(F.content_type.in_({"text", "photo", "video", "voice", "document"}))
async def handle_chat_message(message: Message, session: AsyncSession, redis: Redis, bot: Bot) -> None:
    if message.text and message.text in ALL_BTN_TEXTS:
        return

    user = await UserRepository(session).get_by_telegram_id(message.from_user.id)
    if not user:
        return

    antispam = AntiSpamService(redis)

    # Mute check
    if await antispam.is_muted(message.from_user.id):
        await message.answer("🔇 Ты временно заглушён за спам. Подожди немного.")
        return

    # Link filter (non-premium only)
    if not user.is_premium and message.text:
        if antispam.contains_link(message.text):
            await message.answer("🚫 Отправка ссылок запрещена.")
            return

    # Spam check (text only, non-premium)
    if not user.is_premium and message.text:
        is_spam, count = await antispam.check_spam(message.from_user.id, message.text)
        if is_spam:
            await message.answer(
                f"⚠️ Ты отправляешь одинаковые сообщения.\n"
                f"🔇 Ты заглушён на 5 минут."
            )
            return
        if count == 2:
            await message.answer("⚠️ Предупреждение: не повторяй одно и то же сообщение.")

    svc = ChatService(session, redis, bot)
    delivered = await svc.forward_message(message, message.from_user.id)

    if not delivered:
        await message.answer(
            "Сейчас у тебя нет активного чата.\nНажми «Найти собеседника».",
            reply_markup=main_menu(),
        )
