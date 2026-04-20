import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage

from app.bot.handlers import chat, profile, start
from app.bot.middlewares.db_session import DbSessionMiddleware
from app.bot.middlewares.redis_middleware import RedisMiddleware
from app.database.session import create_tables
from app.matching.redis_client import close_redis, get_redis
from config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def main() -> None:
    redis = get_redis()
    storage = RedisStorage(redis)

    # Исправлено: современный способ передачи parse_mode
    bot = Bot(token=settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher(storage=storage)

    dp.message.middleware(DbSessionMiddleware())
    dp.message.middleware(RedisMiddleware(redis))
    dp.callback_query.middleware(DbSessionMiddleware())
    dp.callback_query.middleware(RedisMiddleware(redis))

    dp.include_router(start.router)
    dp.include_router(profile.router)
    dp.include_router(chat.router)

    await create_tables()

    logger.info("Bot started.")
    try:
        # Исправлено: убрано лишнее bot=bot
        await dp.start_polling(bot)
    finally:
        await close_redis()
        await bot.session.close()
        logger.info("Bot stopped.")


if __name__ == "__main__":
    asyncio.run(main())