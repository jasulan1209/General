import json
import time
from dataclasses import dataclass

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import ActiveSession, Chat, Gender, UserStatus
from app.database.repositories.user_repository import UserRepository

SEARCH_QUEUE_KEY = "search_queue"
PREMIUM_QUEUE_KEY = "search_queue:premium"


def _state_key(user_id: int) -> str:
    return f"user:{user_id}:state"


@dataclass(frozen=True)
class MatchResult:
    chat_id: int
    user1_id: int
    user2_id: int


class UserStateManager:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def get_state(self, user_id: int) -> str:
        state = await self._redis.get(_state_key(user_id))
        return state or UserStatus.idle.value

    async def set_state(self, user_id: int, status: UserStatus) -> None:
        await self._redis.set(_state_key(user_id), status.value)

    async def is_chatting(self, user_id: int) -> bool:
        return await self.get_state(user_id) == UserStatus.chatting.value

    async def is_searching(self, user_id: int) -> bool:
        return await self.get_state(user_id) == UserStatus.searching.value


class SearchQueue:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    def _queue_key(self, premium: bool) -> str:
        return PREMIUM_QUEUE_KEY if premium else SEARCH_QUEUE_KEY

    async def contains(self, user_id: int) -> bool:
        for key in (PREMIUM_QUEUE_KEY, SEARCH_QUEUE_KEY):
            items = await self._redis.lrange(key, 0, -1)
            if any(json.loads(i)["user_id"] == user_id for i in items):
                return True
        return False

    async def push(self, user_id: int, premium: bool = False) -> None:
        payload = json.dumps({"user_id": user_id, "timestamp": int(time.time()), "premium": premium})
        await self._redis.rpush(self._queue_key(premium), payload)

    async def remove(self, user_id: int) -> None:
        for key in (PREMIUM_QUEUE_KEY, SEARCH_QUEUE_KEY):
            items = await self._redis.lrange(key, 0, -1)
            for item in items:
                if json.loads(item)["user_id"] == user_id:
                    await self._redis.lrem(key, 1, item)
                    return

    async def peek_all(self) -> list[dict]:
        result = []
        for key in (PREMIUM_QUEUE_KEY, SEARCH_QUEUE_KEY):
            items = await self._redis.lrange(key, 0, -1)
            result.extend(json.loads(i) for i in items)
        return result


class Matcher:
    def __init__(self, redis: Redis, session: AsyncSession) -> None:
        self._state = UserStateManager(redis)
        self._queue = SearchQueue(redis)
        self._session = session
        self._repo = UserRepository(session)

    async def add_to_queue(self, user_id: int, premium: bool = False) -> None:
        if await self._state.is_chatting(user_id):
            raise RuntimeError("Ты уже в чате.")
        if await self._queue.contains(user_id):
            raise RuntimeError("Ты уже в очереди поиска.")
        await self._queue.push(user_id, premium)
        await self._state.set_state(user_id, UserStatus.searching)

    async def try_match(self, initiator_tg_id: int) -> MatchResult | None:
        initiator = await self._repo.get_by_telegram_id(initiator_tg_id)
        if not initiator:
            return None

        candidates = [c for c in await self._queue.peek_all() if c["user_id"] != initiator_tg_id]
        partner_data = await self._find_compatible(initiator, candidates)
        if not partner_data:
            return None

        await self._queue.remove(initiator_tg_id)
        await self._queue.remove(partner_data["user_id"])

        partner = await self._repo.get_by_telegram_id(partner_data["user_id"])
        if not partner:
            return None

        chat = Chat(user1_id=initiator.id, user2_id=partner.id)
        self._session.add(chat)
        await self._session.flush()

        for db_user in (initiator, partner):
            self._session.add(ActiveSession(user_id=db_user.id, chat_id=chat.id))
        await self._session.flush()

        await self._state.set_state(initiator_tg_id, UserStatus.chatting)
        await self._state.set_state(partner_data["user_id"], UserStatus.chatting)

        return MatchResult(chat_id=chat.id, user1_id=initiator_tg_id, user2_id=partner_data["user_id"])

    async def _find_compatible(self, initiator, candidates: list[dict]) -> dict | None:
        for candidate in candidates:
            partner = await self._repo.get_by_telegram_id(candidate["user_id"])
            if not partner:
                continue
            if self._compatible(initiator, partner) and self._compatible(partner, initiator):
                return candidate
        return None

    def _compatible(self, seeker, target) -> bool:
        if seeker.preferred_gender and seeker.preferred_gender != Gender.any.value:
            if target.gender != seeker.preferred_gender:
                return False
        if seeker.preferred_age_min and target.age:
            if target.age < seeker.preferred_age_min:
                return False
        if seeker.preferred_age_max and target.age:
            if target.age > seeker.preferred_age_max:
                return False
        return True

    async def remove_from_queue(self, user_id: int) -> None:
        await self._queue.remove(user_id)
        await self._state.set_state(user_id, UserStatus.idle)


class MatchmakingService:
    def __init__(self, redis: Redis, session: AsyncSession) -> None:
        self._matcher = Matcher(redis, session)
        self._state = UserStateManager(redis)
        self._repo = UserRepository(session)

    async def start_search(self, tg_id: int) -> MatchResult | None:
        user = await self._repo.get_by_telegram_id(tg_id)
        premium = user.is_premium if user else False
        await self._matcher.add_to_queue(tg_id, premium)
        return await self._matcher.try_match(tg_id)

    async def stop_search(self, tg_id: int) -> None:
        await self._matcher.remove_from_queue(tg_id)

    async def get_user_state(self, tg_id: int) -> str:
        return await self._state.get_state(tg_id)
