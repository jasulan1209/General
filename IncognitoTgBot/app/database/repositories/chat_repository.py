from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import ActiveSession, Chat, Message


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_active_session(self, user_id: int) -> ActiveSession | None:
        result = await self._session.execute(
            select(ActiveSession).where(ActiveSession.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_partner_session(self, chat_id: int, user_id: int) -> ActiveSession | None:
        result = await self._session.execute(
            select(ActiveSession).where(
                ActiveSession.chat_id == chat_id,
                ActiveSession.user_id != user_id,
            )
        )
        return result.scalar_one_or_none()

    async def close_chat(self, chat_id: int) -> None:
        result = await self._session.execute(
            select(Chat).where(Chat.id == chat_id)
        )
        chat = result.scalar_one_or_none()
        if chat:
            chat.closed_at = datetime.utcnow()

        sessions = await self._session.execute(
            select(ActiveSession).where(ActiveSession.chat_id == chat_id)
        )
        for session_row in sessions.scalars().all():
            await self._session.delete(session_row)

    async def log_message(
        self,
        chat_id: int,
        sender_id: int,
        msg_type: str,
        content: str,
    ) -> Message:
        message = Message(
            chat_id=chat_id,
            sender_id=sender_id,
            type=msg_type,
            content=content,
        )
        self._session.add(message)
        await self._session.flush()
        return message
