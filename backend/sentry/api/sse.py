"""SSE 协议格式化 — id:/event:/data: 标准 SSE 块 + StreamingResponse 包装。"""
import json
from fastapi.responses import StreamingResponse


def sse_block(event: str, data, event_id: int | None = None) -> str:
    prefix = f"id: {event_id}\n" if event_id is not None else ""
    return f"{prefix}event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def sse_stream(agen):
    """把 AgentRuntime 的异步生成器包装为 SSE StreamingResponse。"""
    async def event_stream():
        async for event in agen:
            yield sse_block(
                event.get("event", "text"),
                event.get("data", ""),
                event.get("event_id"),
            )
    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-cache"},
    )
