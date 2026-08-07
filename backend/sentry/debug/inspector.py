"""调试查询器 — 只依赖 infra 层，不 import 任何业务。

四种诊断命令（python -m sentry.debug.cli）：
  session   → MySQL 会话行 + Redis 中断快照 + 各 key TTL
  interrupt → 中断快照详情（停在哪个中断）
  events    → 事件流 Trace 全量
  delivered → 已投递消息 ID 集合（诊断跨子图重复重发）
"""
import json
from sqlalchemy import select, func
from sentry.database import async_session_factory
from sentry.models.session import AgentSession
from sentry.models.message import Message
from sentry.redis_client import get_redis
from sentry.keys import Keys


class SessionInspector:
    def __init__(self, keys: Keys | None = None):
        self.keys = keys or Keys()

    async def _get_state(self, redis, session_id: str) -> dict | None:
        raw = await redis.get(self.keys.state(session_id))
        return json.loads(raw) if raw else None

    async def session(self, session_id: str) -> dict:
        """MySQL 会话行 + Redis 快照 + 关键 key TTL。"""
        row = None
        msg_count = 0
        async with async_session_factory() as db:
            s = await db.get(AgentSession, session_id)
            if s is not None:
                row = {
                    "id": s.id,
                    "status": s.status.value,
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                    "ended_at": s.ended_at.isoformat() if s.ended_at else None,
                }
                msg_count = await db.scalar(
                    select(func.count()).select_from(Message).where(Message.session_id == session_id)
                ) or 0

        redis = await get_redis()
        state = await self._get_state(redis, session_id)

        ttl = {}
        for name, key in [
            ("lock", self.keys.lock(session_id)),
            ("last_active", self.keys.last_active(session_id)),
            ("state", self.keys.state(session_id)),
            ("delivered", self.keys.delivered(session_id)),
            ("resurrect", self.keys.resurrect(session_id)),
            ("trace", self.keys.trace(session_id)),
        ]:
            t = await redis.ttl(key)
            ttl[name] = t if t >= 0 else ("不存在" if t == -2 else "持久")

        return {"session": row, "message_count": msg_count, "state": state, "key_ttl": ttl}

    async def interrupt(self, session_id: str) -> dict:
        """中断快照详情。"""
        redis = await get_redis()
        state = await self._get_state(redis, session_id)
        if not state:
            return {"session_id": session_id, "interrupt": None}
        return {"session_id": session_id, "interrupt": state}

    async def events(self, session_id: str) -> dict:
        """事件流 Trace 全量。"""
        from sentry.service.trace import Trace

        redis = await get_redis()
        trace = Trace(redis, self.keys)
        return {"session_id": session_id, "events": await trace.events(session_id)}

    async def delivered(self, session_id: str) -> dict:
        """已投递消息 ID 集合 + 按 event_id 反查内容。"""
        redis = await get_redis()
        ids = [x.decode() for x in await redis.smembers(self.keys.delivered(session_id))]

        details = []
        if ids:
            async with async_session_factory() as db:
                rows = (
                    await db.execute(
                        select(Message).where(Message.event_id.in_(ids))
                    )
                ).scalars().all()
                by_event = {m.event_id: m for m in rows}
            for mid in sorted(ids):
                m = by_event.get(mid)
                details.append({
                    "event_id": mid,
                    "content": m.content if m else None,
                    "role": m.role if m else None,
                    "created_at": m.created_at.isoformat() if m and m.created_at else None,
                })

        return {"session_id": session_id, "count": len(ids), "messages": details}
