"""记忆压缩 — 超阈值触发 LLM 摘要，阈值/保留数/prompt 全配置化。

在 classify 类节点开头调用 maybe_compress(state)，旧消息压缩为摘要注入 memory_summary。
"""
from sentry.config import settings

DEFAULT_COMPRESS_PROMPT = """将以下对话压缩成一段简洁摘要（中文，150字以内），保留关键信息:
- 用户提供过的身份信息、参数（ID、号码等）
- 用户做过什么操作、进行到哪一步
- 查询条件与结果
- 用户的重要偏好或诉求
- 如果已有旧摘要，合并更新

旧摘要（如有）:
{existing}

对话:
{messages}

输出纯文本摘要，不要JSON。"""


class MemoryManager:
    def __init__(self, llm, max_messages: int | None = None,
                 keep_recent: int | None = None, prompt: str | None = None):
        self.llm = llm
        self.max_messages = max_messages or settings.memory_max_messages
        self.keep_recent = keep_recent or settings.memory_keep_recent
        self.prompt = prompt or DEFAULT_COMPRESS_PROMPT

    def get_recent_messages(self, state, n: int | None = None):
        msgs = state.get("messages") or []
        return msgs[-(n or self.keep_recent):]

    def role_of(self, m) -> str:
        if isinstance(m, dict):
            return "用户" if m.get("role") == "user" else "助手"
        return "用户" if m.__class__.__name__ == "HumanMessage" else "助手"

    def format_history(self, msgs, limit: int = 200) -> str:
        return "\n".join(
            f"{self.role_of(m)}: {m.content[:limit] if hasattr(m, 'content') else str(m)[:limit]}"
            for m in msgs
        )

    async def maybe_compress(self, state) -> str | None:
        """消息数超阈值则压缩。返回新摘要（未触发返回 None），同时更新 state['memory_summary']。"""
        msgs = state.get("messages") or []
        if len(msgs) <= self.max_messages:
            return None
        to_compress = msgs[:-self.keep_recent]
        existing = state.get("memory_summary", "") or ""
        messages_text = self.format_history(to_compress, limit=200)
        try:
            content = await self.llm.complete(
                [{"role": "user", "content": self.prompt.format(
                    existing=existing, messages=messages_text)}],
                temperature=0.3, max_tokens=300,
            )
        except Exception as e:
            print(f"[memory] compress error: {e}")
            return None
        summary = f"{existing}\n{content}".strip() if existing else content
        state["memory_summary"] = summary
        print(f"[memory] compressed {len(to_compress)} msgs -> {len(content)} chars")
        return summary
