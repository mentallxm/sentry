"""build_graph — 数据驱动主图骨架。

路由拓扑：classify → [token_gate 若需令牌] → 业务节点/子图 → _after_node → END
clarify / simple 为框架内置叶子节点。

业务方只需声明 BusinessSpec，即可得到完整的意图→子图→中断→统一收尾主图。
"""
import inspect
from dataclasses import dataclass, field
from typing import Any, Callable, Type
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.base import BaseCheckpointSaver
from sentry.core.state import AgentState
from sentry.core.token_gate import build_token_gate


@dataclass
class BusinessSpec:
    intents: list[str]
    classify_prompt: str
    clarify_prompt: str
    give_up_text: str
    routes: dict[str, str]                          # 意图 → 节点/子图名
    requires_token: set[str] = field(default_factory=set)
    nodes: dict[str, Callable | Any] = field(default_factory=dict)   # 业务节点/子图
    simple_texts: dict[str, str] = field(default_factory=dict)
    simple_node: Callable | None = None
    after_node: Callable | None = None              # 业务清理/链式跳转钩子
    cancel_text: str = "好的，已取消当前操作。"
    max_clarify: int = 3
    state_cls: Type = AgentState
    checkpointer: BaseCheckpointSaver | None = None  # 默认 MemorySaver，可换 MySQL


RESERVED_NODES = {"classify", "token_gate", "clarify", "simple", "_after_node"}


# ── 内部工具 ──
def _last_user_msg(state) -> str:
    for m in reversed(state.get("messages") or []):
        if isinstance(m, dict):
            role = m.get("role")
        else:
            role = "user" if m.__class__.__name__ == "HumanMessage" else "assistant"
        if role == "user":
            content = m.get("content") if isinstance(m, dict) else getattr(m, "content", "")
            if content:
                return content
    return ""


# ── 内置节点工厂 ──
def _make_classify_node(spec: BusinessSpec, llm, memory):
    async def classify_node(state):
        new_summary = await memory.maybe_compress(state)
        last_msg = _last_user_msg(state)
        history = memory.format_history(memory.get_recent_messages(state))
        count = state.get("clarify_count", 0)
        summary = state.get("memory_summary", "") or ""

        context = ""
        if summary:
            context += f"[对话摘要] {summary}\n"
        if history:
            context += f"对话:\n{history}"
        user_content = f"{context}\n\n最新消息: {last_msg}" if context else last_msg

        intents_str = ", ".join(spec.intents)
        system = f"{spec.classify_prompt}\n\n可选意图: {intents_str}\n只输出JSON: {{\"intent\":\"<意图名>\"}}"
        intent = "ambiguous"
        try:
            data = await llm.json([
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ], temperature=0.1)
            intent = data.get("intent", "ambiguous")
            if intent not in spec.intents:
                intent = "ambiguous"
            print(f"[classify] {last_msg[:40]} -> {intent}")
        except Exception as e:
            print(f"[classify] error: {e}")

        result: dict = {"intent": intent, "_cancelled": False}
        if new_summary:
            result["memory_summary"] = new_summary

        if intent == "ambiguous":
            count += 1
            result["clarify_count"] = count
            if count >= spec.max_clarify:
                result["intent"] = "give_up"
                result["clarify_text"] = spec.give_up_text
                result["clarify_count"] = 0
            else:
                result["clarify_text"] = await _clarify_text(spec, llm, last_msg)
        else:
            result["clarify_count"] = 0
        return result
    return classify_node


async def _clarify_text(spec: BusinessSpec, llm, last_msg: str) -> str:
    fallback = "请问您需要什么帮助？"
    try:
        text = await llm.complete([
            {"role": "system", "content": spec.clarify_prompt},
            {"role": "user", "content": last_msg},
        ], temperature=0.5, max_tokens=80)
        return text or fallback
    except Exception:
        return fallback


def _make_simple_node(spec: BusinessSpec):
    if spec.simple_node:
        return spec.simple_node

    def simple_node(state):
        intent = state.get("intent", "")
        text = spec.simple_texts.get(intent, "请问您需要什么帮助？")
        result: dict = {"messages": [{"role": "assistant", "content": text}]}
        if intent == "cancel":
            # 取消 → 清空路由状态，不触发反馈，会话保持活跃
            result.update({
                "pending_intent": None, "intent": None, "_cancelled": False,
                "needs_feedback": False,
            })
        return result
    return simple_node


def _make_clarify_node(spec: BusinessSpec):
    def clarify_node(state):
        text = state.get("clarify_text") or "请问您需要什么帮助？"
        return {"messages": [{"role": "assistant", "content": text}]}
    return clarify_node


def _make_after_node(spec: BusinessSpec):
    def after_node(state):
        if state.get("_cancelled"):
            # 统一取消收尾：发 cancel_text + 清空路由状态 + 不触发反馈
            return {
                "messages": [{"role": "assistant", "content": spec.cancel_text}],
                "_cancelled": False,
                "needs_feedback": False,
                "pending_intent": None,
                "_after_route": "end",
            }
        if spec.after_node:
            result = spec.after_node(state)
            if inspect.isawaitable(result):
                return result
            return result
        return {"_after_route": "end"}
    return after_node


# ── 路由函数 ──
def _route(spec: BusinessSpec):
    def route(state):
        intent = state.get("intent", "")
        if intent in spec.requires_token:
            return "token_gate"
        if intent in ("ambiguous", "give_up"):
            return "clarify"
        return spec.routes.get(intent, "simple")
    return route


def _post_token_route(spec: BusinessSpec):
    """令牌门通过后 → 按原意图路由到目标节点。"""
    def route(state):
        if state.get("_cancelled"):
            return "_after_node"
        intent = state.get("intent", "")
        if intent in ("ambiguous", "give_up"):
            return "clarify"
        return spec.routes.get(intent, "simple")
    return route


def _after_router(state):
    return state.get("_after_route", "end")


def _route_map(spec: BusinessSpec) -> dict:
    m = {"token_gate": "token_gate", "clarify": "clarify", "simple": "simple", "_after_node": "_after_node"}
    for name in spec.nodes:
        m[name] = name
    return m


def _after_route_map(spec: BusinessSpec) -> dict:
    m = {"end": END}
    for name in spec.nodes:
        m[name] = name
    m.update({"clarify": "clarify", "simple": "simple", "token_gate": "token_gate", "_after_node": "_after_node"})
    return m


# ── 主图构建 ──
def build_graph(spec: BusinessSpec, llm, memory) -> Any:
    """返回编译后的 StateGraph。checkpointer 默认 MemorySaver，可经 spec.checkpointer 替换。"""
    for name in spec.nodes:
        if name in RESERVED_NODES:
            raise ValueError(f"业务节点名 {name} 与运行时保留节点冲突")

    g = StateGraph(spec.state_cls)
    g.add_node("classify", _make_classify_node(spec, llm, memory))
    g.add_node("token_gate", build_token_gate(spec.state_cls))
    g.add_node("clarify", _make_clarify_node(spec))
    g.add_node("simple", _make_simple_node(spec))
    g.add_node("_after_node", _make_after_node(spec))
    for name, node in spec.nodes.items():
        g.add_node(name, node)

    g.set_entry_point("classify")
    g.add_conditional_edges("classify", _route(spec), _route_map(spec))
    g.add_conditional_edges("token_gate", _post_token_route(spec), _route_map(spec))
    g.add_conditional_edges("_after_node", _after_router, _after_route_map(spec))

    # 业务节点统一进 _after_node 收尾（simple/clarify/token_gate 是叶子）
    for name in spec.nodes:
        g.add_edge(name, "_after_node")

    g.add_edge("simple", END)
    g.add_edge("clarify", END)

    return g.compile(checkpointer=spec.checkpointer or MemorySaver())
