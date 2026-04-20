from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey,
    Integer, String, Text, UniqueConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class UserStatus(str, Enum):
    idle = "idle"
    searching = "searching"
    chatting = "chatting"
    onboarding = "onboarding"


class Gender(str, Enum):
    male = "male"
    female = "female"
    any = "any"


class MessageType(str, Enum):
    text = "text"
    photo = "photo"
    video = "video"
    voice = "voice"
    document = "document"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    internal_id: Mapped[str] = mapped_column(String(12), unique=True, nullable=False, index=True)
    nickname: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    status: Mapped[str] = mapped_column(String(16), default=UserStatus.onboarding.value, nullable=False)

    # Profile
    gender: Mapped[str | None] = mapped_column(String(8), nullable=True)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    interests: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Search preferences
    preferred_gender: Mapped[str] = mapped_column(String(8), default=Gender.any.value, nullable=False)
    preferred_age_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_age_max: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Premium
    is_premium: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    premium_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Moderation
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ban_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    muted_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    warn_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    chats_as_user1: Mapped[list[Chat]] = relationship("Chat", foreign_keys="Chat.user1_id", back_populates="user1")
    chats_as_user2: Mapped[list[Chat]] = relationship("Chat", foreign_keys="Chat.user2_id", back_populates="user2")
    messages: Mapped[list[Message]] = relationship("Message", back_populates="sender")
    active_session: Mapped[ActiveSession | None] = relationship("ActiveSession", back_populates="user", uselist=False)

    @staticmethod
    def generate_internal_id() -> str:
        return uuid.uuid4().hex[:8].upper()

    @property
    def interests_list(self) -> list[str]:
        if not self.interests:
            return []
        return [i.strip() for i in self.interests.split(",") if i.strip()]

    def __repr__(self) -> str:
        return f"<User id={self.id} tg={self.telegram_id}>"


class Chat(Base):
    __tablename__ = "chats"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user1_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    user2_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    user1: Mapped[User] = relationship("User", foreign_keys=[user1_id], back_populates="chats_as_user1")
    user2: Mapped[User] = relationship("User", foreign_keys=[user2_id], back_populates="chats_as_user2")
    messages: Mapped[list[Message]] = relationship("Message", back_populates="chat")
    active_sessions: Mapped[list[ActiveSession]] = relationship("ActiveSession", back_populates="chat")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(Integer, ForeignKey("chats.id"), nullable=False, index=True)
    sender_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(String(4096), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)

    chat: Mapped[Chat] = relationship("Chat", back_populates="messages")
    sender: Mapped[User] = relationship("User", back_populates="messages")


class ActiveSession(Base):
    __tablename__ = "active_sessions"
    __table_args__ = (UniqueConstraint("user_id", name="uq_active_session_user"),)

    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), primary_key=True)
    chat_id: Mapped[int] = mapped_column(Integer, ForeignKey("chats.id"), nullable=False, index=True)

    user: Mapped[User] = relationship("User", back_populates="active_session")
    chat: Mapped[Chat] = relationship("Chat", back_populates="active_sessions")
