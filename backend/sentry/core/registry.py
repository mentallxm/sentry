"""两大注册表 — EventRegistry（中断负载→SSE 事件）+ ResumeRegistry（resume handler）。

业务方通过注册表声明"中断长什么样、怎么恢复"，sentry 运行时据此编排，
不用改 sentry 代码即可接入任意新中断类型。
"""
from dataclasses import dataclass
from typing import Any, Awaitable, Callable
from redis.asyncio import Redis


@dataclass(frozen=True)
class InterruptSpec:
    key: str                            # 中断负载的 sse_event 字段值
    snapshot: str                       # Redis 状态快照的 interrupt 名（wait_xxx）
    event: str                          # 下发给前端的 SSE 事件名
    data: Callable[[dict], Any] | None = None   # 中断负载 → SSE data；None 透传


class EventRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, InterruptSpec] = {}

    def register(self, spec: InterruptSpec) -> None:
        self._specs[spec.key] = spec

    def get(self, key: str) -> InterruptSpec | None:
        return self._specs.get(key)

    def keys(self) -> list[str]:
        return list(self._specs.keys())


class ResumeRejected(Exception):
    """resume handler 拒绝继续（如令牌校验失败）→ 运行时下发 error 事件。"""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


@dataclass
class ResumeHandler:
    name: str
    build: Callable[[Redis, str, dict], Awaitable[dict]]   # (redis, session_id, data) → resume_value


class ResumeRegistry:
    def __init__(self) -> None:
        self._handlers: dict[str, ResumeHandler] = {}

    def register(self, handler: ResumeHandler) -> None:
        self._handlers[handler.name] = handler

    def get(self, name: str) -> ResumeHandler | None:
        return self._handlers.get(name)

    def names(self) -> list[str]:
        return list(self._handlers.keys())
