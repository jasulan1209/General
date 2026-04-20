import random
import string

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import User
from app.database.repositories.user_repository import UserRepository

_ALPHABET = string.ascii_uppercase + string.digits
_ID_LENGTH = 5


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = UserRepository(session)

    async def get_or_create_user(self, telegram_id: int, nickname: str) -> tuple[User, bool]:
        user = await self._repo.get_by_telegram_id(telegram_id)
        if user:
            return user, False

        internal_id = await self._generate_unique_internal_id()
        user = await self._repo.create(
            telegram_id=telegram_id,
            internal_id=internal_id,
            nickname=nickname,
        )
        return user, True

    async def _generate_unique_internal_id(self) -> str:
        while True:
            candidate = "".join(random.choices(_ALPHABET, k=_ID_LENGTH))
            existing = await self._repo.get_by_internal_id(candidate)
            if not existing:
                return candidate
