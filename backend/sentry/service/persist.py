"""持久化层 — 会话校验 + 消息/反馈写入。

业务方可在构建 runtime 时注入自定义 Persist（如对接自己的用户体系），
实现相同的 validate_session / save_messages / save_feedback 接口即可。
"""
import uuid
from datetime import datetime
from sqlalchemy import select
from sentry.config import CHINA_TZ
from sentry.database import async_session_factory
from sentry.keys import Keys, default_keys
from sentry.models.session import AgentSession, AgentSessionStatus
from sentry.models.message import Message
from sentry.models.feedback import Feedback, FeedbackStatus


class Persist:
    def __init__(self, db_factory=None, keys: Keys | None = None):
        self.db_factory = db_factory or async_session_factory
        self.keys = keys or default_keys

    async def validate_session(self, session_id: str, redis) -> str | None:
        """校验会话是否可用。返回 None 表示 OK，否则返回错误消息。

        含 3 层超时状态机：active 直接过；completed + 复活窗口内可恢复；
        archived / 窗口过期拒绝。
        """
        async with self.db_factory() as db:
            result = await db.execute(select(AgentSession).where(AgentSession.id == session_id))
            s = result.scalar_one_or_none()
            if not s:
                return "会话不存在，请刷新页面重新开始"
            if s.status == AgentSessionStatus.active:
                return None
            if s.status == AgentSessionStatus.archived:
                return "会话已归档，请刷新页面重新开始"
            if s.status == AgentSessionStatus.completed:
                done = await redis.get(self.keys.feedback_done(session_id))
                resurrect = await redis.get(self.keys.resurrect(session_id))
                if done or resurrect:
                    async with self.db_factory() as db2:
                        r2 = await db2.execute(select(AgentSession).where(AgentSession.id == session_id))
                        s2 = r2.scalar_one_or_none()
                        if s2:
                            s2.status = AgentSessionStatus.active
                            s2.ended_at = None
                            await db2.commit()
                    if resurrect:
                        # 超时结束的会话复活 → 本轮结束补弹反馈（评上次）
                        await redis.delete(self.keys.resurrect(session_id))
                        await redis.setex(self.keys.feedback_pending(session_id), 900, "1")
                    await redis.delete(self.keys.feedback_done(session_id))
                    return None
                return "会话已结束，请刷新页面重新开始"
        return None

    async def save_messages(self, session_id: str, user_msg: str,
                            assistant_msgs: list[str | tuple[str, str]]) -> None:
        """assistant_msgs 元素：str 或 (event_id, str)。event_id 为 LangGraph 消息 ID，与 delivered 集合对应。"""
        try:
            async with self.db_factory() as db:
                db.add(Message(id=str(uuid.uuid4()), session_id=session_id, role="user",
                               content=user_msg, created_at=datetime.now(CHINA_TZ)))
                for item in assistant_msgs:
                    if isinstance(item, tuple):
                        event_id, text = item
                    else:
                        event_id, text = None, item
                    db.add(Message(id=str(uuid.uuid4()), session_id=session_id, role="assistant",
                                   content=text, event_id=event_id,
                                   created_at=datetime.now(CHINA_TZ)))
                await db.commit()
        except Exception as e:
            print(f"[persist] save_messages error: {e}")

    async def save_feedback(self, session_id: str, score: int | None, comment: str | None,
                            status: FeedbackStatus = FeedbackStatus.rated) -> None:
        async with self.db_factory() as db:
            db.add(Feedback(session_id=session_id, score=score, comment=comment, status=status))
            await db.commit()

    async def mark_completed(self, session_id: str) -> None:
        async with self.db_factory() as db:
            r = await db.execute(select(AgentSession).where(AgentSession.id == session_id))
            s = r.scalar_one_or_none()
            if s:
                s.status = AgentSessionStatus.completed
                s.ended_at = datetime.now(CHINA_TZ)
                await db.commit()

    async def mark_archived(self, session_id: str) -> None:
        async with self.db_factory() as db:
            r = await db.execute(select(AgentSession).where(AgentSession.id == session_id))
            s = r.scalar_one_or_none()
            if s and s.status != AgentSessionStatus.archived:
                s.status = AgentSessionStatus.archived
                await db.commit()
