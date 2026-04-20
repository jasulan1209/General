from aiogram import Bot
from aiogram.types import Message
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import MessageType, UserStatus
from app.database.repositories.chat_repository import ChatRepository
from app.database.repositories.user_repository import UserRepository
from app.matching.matcher import UserStateManager


class ChatService:
    def __init__(self, session: AsyncSession, redis: Redis, bot: Bot) -> None:
        self._chat_repo = ChatRepository(session)
        self._user_repo = UserRepository(session)
        self._state = UserStateManager(redis)
        self._bot = bot

    async def forward_message(self, message: Message, sender_tg_id: int) -> bool:
        sender = await self._user_repo.get_by_telegram_id(sender_tg_id)
        if not sender:
            return False

        active = await self._chat_repo.get_active_session(sender.id)
        if not active:
            return False

        partner_session = await self._chat_repo.get_partner_session(
            active.chat_id, sender.id
        )
        if not partner_session:
            return False

        partner = await self._user_repo.get_by_telegram_id(partner_session.user_id)
        if not partner:
            return False

        msg_type, content = self._extract_content(message)

        await self._chat_repo.log_message(
            chat_id=active.chat_id,
            sender_id=sender.id,
            msg_type=msg_type,
            content=content,
        )

        await self._send_to_partner(message, partner.telegram_id)
        return True

    async def end_chat(self, sender_tg_id: int) -> list[int]:
        sender = await self._user_repo.get_by_telegram_id(sender_tg_id)
        if not sender:
            return []

        active = await self._chat_repo.get_active_session(sender.id)
        if not active:
            return []

        partner_session = await self._chat_repo.get_partner_session(
            active.chat_id, sender.id
        )

        await self._chat_repo.close_chat(active.chat_id)

        affected_tg_ids: list[int] = [sender_tg_id]

        await self._state.set_state(sender_tg_id, UserStatus.idle)

        if partner_session:
            partner = await self._user_repo.get_by_telegram_id(partner_session.user_id)
            if partner:
                await self._state.set_state(partner.telegram_id, UserStatus.idle)
                affected_tg_ids.append(partner.telegram_id)

        return affected_tg_ids

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_content(self, message: Message) -> tuple[str, str]:
        if message.text:
            return MessageType.text.value, message.text
        if message.photo:
            return MessageType.photo.value, message.photo[-1].file_id
        if message.video:
            return MessageType.video.value, message.video.file_id
        if message.voice:
            return MessageType.voice.value, message.voice.file_id
        if message.document:
            return MessageType.document.value, message.document.file_id
        return MessageType.text.value, ""

    async def _send_to_partner(self, message: Message, partner_tg_id: int) -> None:
        if message.text:
            await self._bot.send_message(partner_tg_id, message.text)
        elif message.photo:
            await self._bot.send_photo(
                partner_tg_id,
                message.photo[-1].file_id,
                caption=message.caption,
            )
        elif message.video:
            await self._bot.send_video(
                partner_tg_id,
                message.video.file_id,
                caption=message.caption,
            )
        elif message.voice:
            await self._bot.send_voice(partner_tg_id, message.voice.file_id)
        elif message.document:
            await self._bot.send_document(
                partner_tg_id,
                message.document.file_id,
                caption=message.caption,
            )
