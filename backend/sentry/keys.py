"""Redis key 工厂 — 全部 key 集中管理，前缀可配（默认 sentry）。

业务方不得硬编码 key 字符串，统一走本工厂，保证命名空间隔离。
"""
from sentry.config import settings


class Keys:
    def __init__(self, prefix: str | None = None):
        self.prefix = prefix or settings.key_prefix
        self._p = f"{self.prefix}:"

    # 会话互斥锁（防并发重复处理）
    def lock(self, session_id: str) -> str:
        return f"{self._p}lock:{session_id}"

    # 最后活跃时间（会话超时判断）
    def last_active(self, session_id: str) -> str:
        return f"{self._p}last_active:{session_id}"

    # 中断状态快照（停在哪个中断）
    def state(self, session_id: str) -> str:
        return f"{self._p}state:{session_id}"

    # 已投递消息 ID 集合（流式去重）
    def delivered(self, session_id: str) -> str:
        return f"{self._p}delivered:{session_id}"

    # 超时结束后的复活窗口标记
    def resurrect(self, session_id: str) -> str:
        return f"{self._p}resurrect:{session_id}"

    # 复活后补弹反馈标记
    def feedback_pending(self, session_id: str) -> str:
        return f"{self._p}feedback_pending:{session_id}"

    # 反馈已触发标记（防调度器重复写 timeout）
    def feedback_triggered(self, session_id: str) -> str:
        return f"{self._p}feedback_triggered:{session_id}"

    # 反馈弹出起始时间（反馈超时判断）
    def feedback_started(self, session_id: str) -> str:
        return f"{self._p}feedback_started:{session_id}"

    # 反馈完成时间（复活窗口判断）
    def feedback_done(self, session_id: str) -> str:
        return f"{self._p}feedback_done:{session_id}"

    # 事件流 Trace（List）
    def trace(self, session_id: str) -> str:
        return f"{self._p}trace:{session_id}"

    # 令牌门：令牌码 + 发送冷却
    def token(self, ident: str) -> str:
        return f"{self._p}token:{ident}"

    def token_cooldown(self, ident: str) -> str:
        return f"{self._p}token_cooldown:{ident}"


default_keys = Keys()
