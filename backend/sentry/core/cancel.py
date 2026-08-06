"""统一取消语义 — CancelDetector 判断用户是否在取消当前操作。

所有中断点消费 `_cancelled`，由主图 _after_node 统一收尾。
"""
DEFAULT_CANCEL_PROMPT = '''判断用户这句话是否在【取消/放弃】当前正在进行的操作。
只输出JSON，不要其他内容。

明确的取消表达 → {"cancel":true}：
- "算了"、"算了吧"、"不弄了"、"取消吧"、"放弃"、"不用了"（流程进行中）

不是取消，正常继续 → {"cancel":false}：
- 确认/接受："确认"、"好的"、"是"、"可以"、"就按你说的办"
- 提供信息："去年买的"、"13800001111"、"报修空调"
- 继续要求："继续"、"我要继续"'''


class CancelDetector:
    def __init__(self, llm, prompt: str | None = None):
        self.llm = llm
        self.prompt = prompt or DEFAULT_CANCEL_PROMPT

    async def detect(self, message: str) -> bool:
        try:
            data = await self.llm.json([
                {"role": "system", "content": self.prompt},
                {"role": "user", "content": message},
            ], temperature=0)
            return bool(data.get("cancel"))
        except Exception:
            return False
