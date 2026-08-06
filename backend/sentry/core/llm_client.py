"""LLM 封装 — 模型名收敛为单一 settings.llm_model。

提供 complete / json / stream_text（真流式逐 token 推 stream_queue）/ detect_cancel。
所有节点一律通过本类调用，禁止再出现硬编码模型名。
"""
import json
from openai import AsyncOpenAI
from sentry.config import settings


class LLM:
    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 model: str | None = None):
        self.api_key = api_key or settings.llm_api_key
        self.base_url = base_url or settings.llm_base_url
        self.model = model or settings.llm_model
        self._client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)

    async def complete(self, messages: list[dict], *, temperature: float = 0.3,
                       max_tokens: int | None = None,
                       response_format: dict | None = None) -> str:
        kwargs: dict = {"model": self.model, "messages": messages, "temperature": temperature}
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if response_format is not None:
            kwargs["response_format"] = response_format
        resp = await self._client.chat.completions.create(**kwargs)
        return (resp.choices[0].message.content or "").strip()

    async def json(self, messages: list[dict], *, temperature: float = 0.1) -> dict:
        content = await self.complete(
            messages, temperature=temperature, response_format={"type": "json_object"}
        )
        try:
            return json.loads(content)
        except Exception:
            return {}

    async def stream_text(self, messages: list[dict], *, stream_queue,
                          temperature: float = 0.5, max_tokens: int | None = None) -> str:
        """真流式：逐 token 推入 stream_queue，返回完整文本。"""
        kwargs: dict = {
            "model": self.model, "messages": messages, "temperature": temperature, "stream": True,
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        stream = await self._client.chat.completions.create(**kwargs)
        full = ""
        async for chunk in stream:
            delta = chunk.choices[0].delta.content or ""
            if delta:
                full += delta
                await stream_queue.put(delta)
        return full

    async def detect_cancel(self, message: str) -> bool:
        """便捷入口：用默认 CancelDetector 判断是否取消。"""
        from sentry.core.cancel import CancelDetector
        return await CancelDetector(self).detect(message)
