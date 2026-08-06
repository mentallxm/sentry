"""greeting 演示 Agent 的业务声明层 — 业务方只写这一层。

意图 greet/demo/cancel/ambiguous；demo 走令牌门 + 真流式 + 确认中断 + 反馈。
"""
from langgraph.graph import StateGraph, END
from sentry.core.graph import BusinessSpec
from sentry.core.interrupt import confirm
from sentry.core.state import AgentState

INTENTS = ["greet", "demo", "cancel", "ambiguous"]

CLASSIFY_PROMPT = """你是 Sentry 演示 Agent 的意图分类器。根据用户的话判断意图，输出JSON。
- greet: 打招呼、寒暄（"你好"、"在吗"）
- demo: 想体验/演示流程、要操作演示、开始演示、看下流程
- cancel: 取消当前正在进行的操作（"算了"、"不弄了"）
- ambiguous: 无法判断"""

CLARIFY_PROMPT = """你是 Sentry 演示 Agent。用户的话意图不明确，请用自然语气引导其输入"演示"或"你好"，30字以内直接输出追问文本。"""

GIVE_UP_TEXT = '抱歉我还是没能确定您需要什么帮助。可以输入"演示"体验完整流程。'

ROUTES = {
    "greet": "simple",
    "demo": "demo_subgraph",
    "cancel": "simple",
}

SIMPLE_TEXTS = {
    "greet": '你好！我是 Sentry 演示 Agent。输入「演示」体验 流式→令牌门→确认→反馈 的完整闭环。',
    "cancel": "好的，已取消当前操作。",
}

# demo 意图需先过令牌门
REQUIRES_TOKEN = {"demo"}


# ── demo 子图节点 ──
async def _stream_reply(state, config=None):
    """真流式节点：逐字符推 stream_queue，验证流式管线。"""
    sq = config.get("configurable", {}).get("stream_queue") if config else None
    text = "演示流程启动，这是一段流式输出的文本，用于验证逐 token 推送。"
    if sq:
        for ch in text:
            await sq.put(ch)
    return {"messages": [{"role": "assistant", "content": text}]}


def _ask_confirm(state):
    result = confirm("确认执行演示操作吗？")
    if result.get("_cancelled"):
        return {"_cancelled": True}
    return {"business": {"demo_confirmed": True}}


def _confirm_router(state) -> str:
    if state.get("_cancelled"):
        return "end"
    return "final_reply"


def _final_reply(state):
    return {"messages": [{"role": "assistant", "content": "演示完成！感谢体验 Sentry 的人机协作闭环。"}],
            "needs_feedback": True}


def build_demo_subgraph():
    g = StateGraph(AgentState)
    g.add_node("stream_reply", _stream_reply)
    g.add_node("ask_confirm", _ask_confirm)
    g.add_node("final_reply", _final_reply)
    g.set_entry_point("stream_reply")
    g.add_edge("stream_reply", "ask_confirm")
    g.add_conditional_edges("ask_confirm", _confirm_router, {
        "final_reply": "final_reply",
        "end": END,
    })
    g.add_edge("final_reply", END)
    return g.compile()


def build_spec() -> BusinessSpec:
    return BusinessSpec(
        intents=INTENTS,
        classify_prompt=CLASSIFY_PROMPT,
        clarify_prompt=CLARIFY_PROMPT,
        give_up_text=GIVE_UP_TEXT,
        routes=ROUTES,
        requires_token=REQUIRES_TOKEN,
        nodes={"demo_subgraph": build_demo_subgraph()},
        simple_texts=SIMPLE_TEXTS,
        cancel_text="好的，已取消当前操作。",
    )
