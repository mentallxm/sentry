"""脚本化驱动 greeting agent — 不经过 HTTP，直接调用 AgentRuntime。

用法：cd backend && .venv/Scripts/python examples/greeting/run_example.py
会看到 text→request_token→(resume token)→text→confirm_card→(resume confirm)→feedback→done 事件流。
"""
import asyncio
import os
import sys

# 支持直接 `python examples/greeting/run_example.py` 执行
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from sentry.database import engine
from sentry.models import Base
from sentry.models.session import AgentSession
from examples.greeting.build import build_runtime


async def main() -> None:
    # Windows 控制台默认 gbk 无法编码 emoji/部分中文 → 强制 utf-8 输出
    sys.stdout.reconfigure(encoding='utf-8')
    # 首次运行建表（生产可用迁移工具替代）
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    runtime = await build_runtime(stream_log_path="logs")

    # 创建会话
    async with runtime.persist.db_factory() as db:
        s = AgentSession()
        db.add(s)
        await db.commit()
        sid = s.id
    print(f"[session] {sid[:12]}\n")

    async def run(agen, label: str) -> None:
        print(f"===== {label} =====")
        async for ev in agen:
            print(f"  [{ev.get('event')}] {ev.get('data')}")
        print()

    await run(runtime.handle_message(sid, "你好"), "发送: 你好")
    await run(runtime.handle_message(sid, "开始演示"), "发送: 开始演示 -> 触发令牌门")
    await run(runtime.resume(sid, "token", {"ident": "demo", "code": "1234"}), "恢复: 令牌")
    await run(runtime.resume(sid, "confirm", {}), "恢复: 确认")
    print("===== 提交反馈（非 SSE） =====")
    await runtime.persist.save_feedback(sid, 5, "很棒")
    print("完成 ✅")


if __name__ == "__main__":
    asyncio.run(main())
