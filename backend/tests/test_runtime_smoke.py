"""冒烟测试 — 进程内跑通 流式 / 中断 / 取消 / 反馈 四断言。

不依赖真实 LLM/Redis/MySQL：注入 FakeLLM + FakeRedis + InMemoryPersist。
"""
import pytest

from sentry.keys import Keys
from examples.greeting.build import build_runtime


# ── 测试替身 ──
class FakeLLM:
    """不调网络的 LLM 替身。classify 返回可控意图。"""

    def __init__(self, intent: str = "demo"):
        self.intent = intent

    async def complete(self, messages, **kwargs) -> str:
        return "好的"

    async def json(self, messages, **kwargs) -> dict:
        return {"intent": self.intent}

    async def stream_text(self, messages, *, stream_queue=None, **kwargs) -> str:
        text = "这是 FakeLLM 的流式回复"
        if stream_queue is not None:
            for ch in text:
                await stream_queue.put(ch)
        return text

    async def detect_cancel(self, message: str) -> bool:
        return False


class FakeRedis:
    """最小 Redis 存根：覆盖 AgentRuntime/Trace 用到的命令。"""

    def __init__(self):
        self._kv: dict[str, str] = {}
        self._sets: dict[str, set] = {}
        self._lists: dict[str, list] = {}

    def _k(self, key) -> str:
        return key.decode() if isinstance(key, bytes) else key

    async def set(self, key, value, nx=False, ex=None):
        k = self._k(key)
        if nx and k in self._kv:
            return None
        self._kv[k] = value
        return True

    async def setex(self, key, seconds, value):
        self._kv[self._k(key)] = value
        return True

    async def get(self, key):
        return self._kv.get(self._k(key))

    async def delete(self, *keys):
        for key in keys:
            k = self._k(key)
            self._kv.pop(k, None)
            self._sets.pop(k, None)
            self._lists.pop(k, None)
        return True

    async def smembers(self, key):
        k = self._k(key)
        return {v.encode() if isinstance(v, str) else v for v in self._sets.get(k, set())}

    async def sadd(self, key, *members):
        k = self._k(key)
        s = self._sets.setdefault(k, set())
        s.update(members)
        return True

    async def expire(self, key, seconds):
        return True

    async def rpush(self, key, *values):
        k = self._k(key)
        self._lists.setdefault(k, []).extend(values)
        return True

    async def lrange(self, key, start, end):
        k = self._k(key)
        lst = self._lists.get(k, [])
        if end < 0:
            return lst[start:]
        return lst[start:end + 1]


class InMemoryPersist:
    def __init__(self):
        self.sessions: dict[str, dict] = {}
        self.messages: list[tuple[str, str, str]] = []
        self.feedbacks: list[dict] = []

    async def validate_session(self, session_id, redis) -> str | None:
        s = self.sessions.get(session_id)
        if not s:
            return "会话不存在"
        if s.get("status") == "archived":
            return "会话已归档"
        return None

    async def save_messages(self, session_id, user_msg, assistant_msgs):
        self.messages.append((session_id, "user", user_msg))
        for item in assistant_msgs:
            text = item[1] if isinstance(item, tuple) else item
            self.messages.append((session_id, "assistant", text))

    async def save_feedback(self, session_id, score, comment, status="rated"):
        self.feedbacks.append({"session_id": session_id, "score": score,
                               "comment": comment, "status": status})

    async def mark_completed(self, session_id):
        self.sessions.setdefault(session_id, {})["status"] = "completed"

    async def mark_archived(self, session_id):
        self.sessions.setdefault(session_id, {})["status"] = "archived"


async def _always_pass_token(redis, data) -> tuple[bool, str | None]:
    return True, None


async def make_runtime(intent: str = "demo"):
    fake_redis = FakeRedis()
    persist = InMemoryPersist()
    sid = f"s-{intent}"
    persist.sessions[sid] = {"status": "active"}
    llm = FakeLLM(intent=intent)
    rt = await build_runtime(
        llm=llm, redis=fake_redis, persist=persist,
        token_validator=_always_pass_token, keys=Keys(prefix="test"),
    )
    return rt, sid


def _types(events) -> list[str]:
    return [e["event"] for e in events]


def _texts(events) -> list[str]:
    return [e["data"] for e in events if e["event"] == "text" and isinstance(e["data"], str)]


@pytest.mark.asyncio
async def test_greet_simple():
    """非中断意图：simple 直接回复，waiting=False，不弹反馈。"""
    rt, sid = await make_runtime(intent="greet")
    events = [e async for e in rt.handle_message(sid, "你好")]
    types = _types(events)
    assert "text" in types and "done" in types
    assert events[-1]["data"] == {"waiting": False}
    assert "feedback" not in types
    assert any("你好" in t for t in _texts(events))


@pytest.mark.asyncio
async def test_streaming_and_interrupt():
    """流式 + 令牌门中断：request_token 事件 + 快照 wait_token。"""
    rt, sid = await make_runtime(intent="demo")
    events = [e async for e in rt.handle_message(sid, "演示")]
    types = _types(events)
    assert "request_token" in types
    assert "done" in types and events[-1]["data"] == {"waiting": True}
    state = await rt.redis.get(rt.keys.state(sid))
    assert state is not None and "wait_token" in state


@pytest.mark.asyncio
async def test_token_resume_streams_and_confirms():
    """令牌通过后：真流式（多个 text 事件）+ 确认中断 confirm_card。"""
    rt, sid = await make_runtime(intent="demo")
    await _drain(rt.handle_message(sid, "演示"))
    events = [e async for e in rt.resume(sid, "token", {"ident": "demo", "code": "1234"})]
    types = _types(events)
    text_count = sum(1 for t in types if t == "text")
    assert text_count >= 2, f"期望多段流式文本，实际 {text_count} 段"
    assert "confirm_card" in types
    assert events[-1]["data"] == {"waiting": True}


@pytest.mark.asyncio
async def test_confirm_resume_triggers_feedback():
    """确认恢复 → final_reply + feedback 事件。"""
    rt, sid = await make_runtime(intent="demo")
    await _drain(rt.handle_message(sid, "演示"))
    await _drain(rt.resume(sid, "token", {"ident": "demo", "code": "1234"}))
    events = [e async for e in rt.resume(sid, "confirm", {})]
    types = _types(events)
    # 反馈不是 LangGraph 中断 → 不占 waiting 位（用户可稍后提交或继续发消息）
    assert "feedback" in types
    assert "done" in types
    assert events[-1]["data"] == {"waiting": False}


@pytest.mark.asyncio
async def test_cancel_short_circuits():
    """确认阶段取消 → cancel_text，不弹反馈，等待位 False。"""
    rt, sid = await make_runtime(intent="demo")
    await _drain(rt.handle_message(sid, "演示"))
    await _drain(rt.resume(sid, "token", {"ident": "demo", "code": "1234"}))
    events = [e async for e in rt.resume(sid, "cancel", {})]
    types = _types(events)
    assert "feedback" not in types
    assert any("已取消" in t for t in _texts(events))
    assert events[-1]["data"] == {"waiting": False}


async def _drain(agen):
    return [e async for e in agen]
