import hashlib
import re
from datetime import datetime

from redis.asyncio import Redis

_URL_PATTERN = re.compile(
    r"(https?://|www\.|\b\S+\.(com|ru|net|org|io|me|tv|co|app|link|site|club)\b)",
    re.IGNORECASE,
)
_SPAM_WINDOW = 60          # seconds to track duplicates
_SPAM_THRESHOLD = 3        # max identical messages in window
_MUTE_SECONDS = 300        # 5 min mute after spam


def _spam_key(user_id: int, msg_hash: str) -> str:
    return f"spam:{user_id}:{msg_hash}"


def _mute_key(user_id: int) -> str:
    return f"mute:{user_id}"


class AntiSpamService:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    def contains_link(self, text: str) -> bool:
        return bool(_URL_PATTERN.search(text))

    async def is_muted(self, user_id: int) -> bool:
        return await self._redis.exists(_mute_key(user_id)) == 1

    async def mute_until(self, user_id: int) -> datetime | None:
        ttl = await self._redis.ttl(_mute_key(user_id))
        if ttl <= 0:
            return None
        from datetime import timezone, timedelta
        return datetime.now(timezone.utc) + timedelta(seconds=ttl)

    async def check_spam(self, user_id: int, text: str) -> tuple[bool, int]:
        """
        Returns (is_spam, current_count).
        Increments counter for identical messages within the time window.
        Auto-mutes if threshold exceeded.
        """
        msg_hash = hashlib.md5(text.strip().lower().encode()).hexdigest()
        key = _spam_key(user_id, msg_hash)

        count = await self._redis.incr(key)
        if count == 1:
            await self._redis.expire(key, _SPAM_WINDOW)

        if count >= _SPAM_THRESHOLD:
            await self._redis.set(_mute_key(user_id), "1", ex=_MUTE_SECONDS)
            return True, count

        return False, count

    async def unmute(self, user_id: int) -> None:
        await self._redis.delete(_mute_key(user_id))
