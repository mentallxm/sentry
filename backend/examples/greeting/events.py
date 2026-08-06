"""事件注册表 — 声明中断负载如何映射到前端 SSE 事件。

业务方只需注册"业务用到的中断"，其余走运行时默认 wait_reply。
"""
from sentry.core.registry import EventRegistry, InterruptSpec


def build_event_registry() -> EventRegistry:
    reg = EventRegistry()
    reg.register(InterruptSpec(
        key="confirm",
        snapshot="wait_confirm",
        event="confirm_card",
        data=lambda ival: ival.get("message", "请确认操作"),
    ))
    reg.register(InterruptSpec(
        key="request_token",
        snapshot="wait_token",
        event="request_token",
        data=lambda ival: {
            "message": ival.get("message") or "请输入令牌",
            "ident": ival.get("ident"),
        },
    ))
    return reg
