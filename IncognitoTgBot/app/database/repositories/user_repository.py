from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self._session.execute(select(User).where(User.telegram_id == telegram_id))
        return result.scalar_one_or_none()

    async def get_by_internal_id(self, internal_id: str) -> User | None:
        result = await self._session.execute(select(User).where(User.internal_id == internal_id))
        return result.scalar_one_or_none()

    async def get_by_db_id(self, user_id: int) -> User | None:
        result = await self._session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def create(self, telegram_id: int, internal_id: str, nickname: str) -> User:
        user = User(telegram_id=telegram_id, internal_id=internal_id, nickname=nickname)
        self._session.add(user)
        await self._session.flush()
        await self._session.refresh(user)
        return user

    async def update_profile(
        self,
        user: User,
        gender: str | None = None,
        age: int | None = None,
        interests: str | None = None,
        preferred_gender: str | None = None,
        preferred_age_min: int | None = None,
        preferred_age_max: int | None = None,
        status: str | None = None,
    ) -> User:
        if gender is not None:
            user.gender = gender
        if age is not None:
            user.age = age
        if interests is not None:
            user.interests = interests
        if preferred_gender is not None:
            user.preferred_gender = preferred_gender
        if preferred_age_min is not None:
            user.preferred_age_min = preferred_age_min
        if preferred_age_max is not None:
            user.preferred_age_max = preferred_age_max
        if status is not None:
            user.status = status
        await self._session.flush()
        return user
