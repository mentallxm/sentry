"""AgentState 通用字段 + business 命名空间合并 reducer。

sentry 运行时只感知通用字段；业务字段全部收敛进 `business` dict，
sentry 不感知具体业务字段名。
"""
from typing import TypedDict, Annotated
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage


def merge_namespace(current: dict | None, update: dict | None) -> dict:
    """business 命名空间 reducer：将业务节点的部分更新合并进 business dict。"""
    if current is None:
        current = {}
    if not update:
        return dict(current)
    merged = dict(current)
    merged.update(update)
    return merged


class AgentState(TypedDict, total=False):
    messages: Annotated[list[BaseMessage], add_messages]
    session_id: str
    # 意图路由
    intent: str | None
    pending_intent: str | None
    clarify_count: int
    clarify_text: str | None
    memory_summary: str | None
    # 统一取消信号 + 链式跳转
    _cancelled: bool
    _after_route: str
    # 反馈
    needs_feedback: bool
    # 令牌门（通用前置门）
    token_key: str | None
    token_verified: bool
    # 业务命名空间
    business: Annotated[dict, merge_namespace]
