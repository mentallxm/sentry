"""消息 ID 去重 — 跨子图/多轮绝不重复输出。

基于 LangGraph 消息自带稳定 UUID 跟踪已发送（Redis delivered 集合），
彻底解决跨子图重复文本导致的"旧消息重发"（前缀 diff 错位）问题。
"""
DELIVERED_TTL = 604800  # 7 天


def assistant_text(m) -> str:
    if isinstance(m, dict):
        if m.get("role") != "assistant":
            return ""
        return m.get("content", "") or ""
    if m.__class__.__name__ == "HumanMessage":
        return ""
    return getattr(m, "content", "") or ""


def collect_assistant_entries(state) -> list[tuple[str, str]]:
    """收集所有 assistant 文本消息 (id, text)，跨 parent + 子图 task，按 id 去重防镜像。

    id 用 LangGraph 消息自带的稳定 UUID；无 id 时退化为用文本做 key。
    """
    entries: list[tuple[str, str]] = []
    seen: set[str] = set()

    def _walk(msgs):
        for m in msgs:
            text = assistant_text(m)
            if not text:
                continue
            mid = m.get("id") if isinstance(m, dict) else getattr(m, "id", None)
            key = mid or text
            if key in seen:
                continue
            seen.add(key)
            entries.append((key, text))

    if state:
        _walk(state.values.get("messages", []) or [])
        if hasattr(state, "tasks") and state.tasks:
            for task in state.tasks:
                if hasattr(task, "state") and task.state:
                    _walk(task.state.values.get("messages", []) or [])
    return entries


async def new_assistant_texts(redis, delivered_key: str, final, streamed: str) -> list[tuple[str, str]]:
    """返回本轮需要补发的 (消息ID, 文本) 列表；消息ID 同步写入 delivered 集合。"""
    entries = collect_assistant_entries(final)
    delivered = {
        d.decode() if isinstance(d, bytes) else d
        for d in await redis.smembers(delivered_key)
    }
    new_msgs: list[tuple[str, str]] = []
    for key, text in entries:
        if key in delivered or text in streamed:
            continue
        new_msgs.append((key, text))
    if entries:
        await redis.sadd(delivered_key, *[k for k, _ in entries])
        await redis.expire(delivered_key, DELIVERED_TTL)
    return new_msgs
