"""通用前置令牌门子图 — 业务声明 requires_token 即自动接入。

令牌门只负责"等待用户提供令牌"，具体校验由业务方通过 token_validator 注入
runtime（见 AgentRuntime），通过后 resume 携带 token_verified=True 放行。
"""
from langgraph.graph import StateGraph, END
from langgraph.types import interrupt
from sentry.core.state import AgentState


def _gate(state: AgentState) -> dict:
    if state.get("token_verified"):
        return {}
    ident = state.get("token_key") or ""
    result = interrupt({"sse_event": "request_token", "type": "token", "ident": ident or None})
    if result.get("_cancelled"):
        return {"_cancelled": True}
    return {"token_key": result.get("ident", ident), "token_verified": True}


def build_token_gate(state_cls=AgentState):
    g = StateGraph(state_cls)
    g.add_node("token_gate", _gate)
    g.set_entry_point("token_gate")
    g.add_edge("token_gate", END)
    return g.compile()
