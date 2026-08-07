"""调试 CLI — python -m sentry.debug.cli <command> <session_id>

只依赖 infra 层（读 .env 连 MySQL/Redis），不 import 任何业务。

命令：
  session   <id>  会话行 + 快照 + key TTL
  interrupt <id>  中断快照详情
  events    <id>  事件流 Trace 全量
  delivered <id>  已投递消息 ID 集合

示例：
  python -m sentry.debug.cli session 58c0496f-cf20-4ec1-9b48-9a331c14175c
  python -m sentry.debug.cli delivered 58c0496f-cf20-4ec1-9b48-9a331c14175c
"""
import asyncio
import argparse
import json
import sys
from sentry.debug.inspector import SessionInspector


def _print(obj) -> None:
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str))


async def _run(cmd: str, session_id: str) -> int:
    inspector = SessionInspector()
    try:
        if cmd == "session":
            _print(await inspector.session(session_id))
        elif cmd == "interrupt":
            _print(await inspector.interrupt(session_id))
        elif cmd == "events":
            _print(await inspector.events(session_id))
        elif cmd == "delivered":
            _print(await inspector.delivered(session_id))
        else:
            print(f"未知命令: {cmd}")
            return 2
    except Exception as exc:
        print(f"[错误] {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Sentry 运行时调试工具")
    parser.add_argument("command", choices=["session", "interrupt", "events", "delivered"])
    parser.add_argument("session_id", help="会话 ID")
    args = parser.parse_args()
    return asyncio.run(_run(args.command, args.session_id))


if __name__ == "__main__":
    raise SystemExit(main())
