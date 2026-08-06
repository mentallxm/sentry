"""事件流 Trace — record/list/archive。

事件以 JSON 追加写入 Redis List（sentry:trace:{session_id}），
archive 读取全量后清空，供调试工具与文档查询。可替换为任意事件总线。
"""
import json
from redis.asyncio import Redis
from sentry.keys import Keys


class Trace:
    def __init__(self, redis: Redis, keys: Keys | None = None):
        self.redis = redis
        self.keys = keys or Keys()

    async def record(self, session_id: str, event: dict) -> None:
        await self.redis.rpush(self.keys.trace(session_id), json.dumps(event, default=str))

    async def events(self, session_id: str) -> list[dict]:
        raw = await self.redis.lrange(self.keys.trace(session_id), 0, -1)
        return [json.loads(e) for e in raw]

    async def archive(self, session_id: str) -> list[dict]:
        events = await self.events(session_id)
        await self.redis.delete(self.keys.trace(session_id))
        return events
