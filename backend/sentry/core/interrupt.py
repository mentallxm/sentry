"""中断负载快捷构造 — 业务节点直接调用，与 langgraph.types.interrupt 交互。

约定负载携带 sse_event 字段，EventRegistry 据此映射到前端 SSE 事件。
"""
from langgraph.types import interrupt


def confirm(message: str, **extra) -> dict:
    """确认中断：弹确认框，等待用户确认/取消。"""
    return interrupt({"sse_event": "confirm", "type": "confirm", "message": message, **extra})


def token(message: str | None = None, ident: str | None = None, **extra) -> dict:
    """令牌门中断：要求用户提供令牌（ident + code），供业务方校验。"""
    return interrupt({
        "sse_event": "request_token", "type": "token",
        "message": message, "ident": ident, **extra,
    })


def reply(message: str, **extra) -> dict:
    """文本中断：等待用户回复自由文本（如描述、追问）。"""
    return interrupt({"sse_event": "reply", "type": "reply", "message": message, **extra})
