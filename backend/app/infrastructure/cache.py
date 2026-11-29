from time import perf_counter

from redis.asyncio import Redis

from app.core.config import Settings


class CacheClient:
    """Cache-only Redis-compatible client. Never use this as task truth."""

    def __init__(self, settings: Settings) -> None:
        self.client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=settings.redis_connect_timeout_seconds,
            socket_timeout=settings.redis_connect_timeout_seconds,
        )

    async def check(self) -> float:
        started = perf_counter()
        await self.client.ping()
        return (perf_counter() - started) * 1000

    async def set_text(self, key: str, value: str, ttl_seconds: int = 30) -> None:
        await self.client.set(key, value, ex=ttl_seconds)

    async def get_text(self, key: str) -> str | None:
        return await self.client.get(key)

    async def delete(self, key: str) -> None:
        await self.client.delete(key)

    async def aclose(self) -> None:
        await self.client.aclose()
