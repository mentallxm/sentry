"""Redis 连接池 — 全局单例。"""
import redis.asyncio as aioredis
from sentry.config import settings

_pool: aioredis.ConnectionPool | None = None


async def get_redis() -> aioredis.Redis:
    global _pool
    if _pool is None:
        _pool = aioredis.ConnectionPool.from_url(
            settings.redis_url, max_connections=20, protocol=2
        )
    return aioredis.Redis(connection_pool=_pool)
