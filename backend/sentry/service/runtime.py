"""AgentRuntime — 流式编排核心。

抽取自 chat_service 的完整管线：会话校验 → 互斥锁 → 活跃心跳 → trace →
LLM 流式逐 token → 去重补发 → 持久化 → 中断事件 → 反馈事件 → done。
全部依赖注入（graph / 注册表 / cancel_detector / llm / persist / redis / trace），
业务方通过 build 装配即可复用，零改动接入。
"""
import asyncio
import json
import os
from datetime import datetime
from langgraph.types import Command
from sentry.config import CHINA_TZ, settings
from sentry.core.dedup import collect_assistant_entries, new_assistant_texts
from sentry.core.registry import ResumeHandler, ResumeRejected


def _ev(event: str, data, event_id: int | None = None) -> dict:
    d = {"event": event, "data": data}
    if event_id is not None:
        d["event_id"] = event_id
    return d


class AgentRuntime:
    def __init__(self, *, graph, event_registry, resume_registry, cancel_detector,
                 llm, persist, redis, keys, trace,
                 token_validator=None, stream_log_path=None,
                 session_timeout_minutes: int | None = None,
                 stream_poll_seconds: float | None = None):
        self.graph = graph
        self.event_registry = event_registry
        self.resume_registry = resume_registry
        self.cancel_detector = cancel_detector
        self.llm = llm
        self.persist = persist
        self.redis = redis
        self.keys = keys
        self.trace = trace
        self.token_validator = token_validator
        self.stream_log_path = stream_log_path
        self.session_timeout_minutes = session_timeout_minutes or settings.session_timeout_minutes
        self.stream_poll_seconds = stream_poll_seconds or settings.stream_poll_seconds
        self._register_builtin_resume_handlers()

    # ── 内置 resume handler（confirm/cancel/reply + 可选 token） ──
    def _register_builtin_resume_handlers(self) -> None:
        async def _confirm(redis, session_id, data):
            return {"action": "confirm", "reply": "确认"}

        async def _cancel(redis, session_id, data):
            return {"action": "cancel", "reply": "取消", "_cancelled": True}

        async def _reply(redis, session_id, data):
            reply_text = (data or {}).get("reply", "")
            resume = {"reply": reply_text}
            if await self.cancel_detector.detect(reply_text):
                resume["_cancelled"] = True
                print(f"[runtime] resume reply cancel_detect('{reply_text[:20]}') -> True")
            return resume

        async def _token(redis, session_id, data):
            ok, err = await self.token_validator(redis, data or {})
            if not ok:
                raise ResumeRejected(err or "令牌错误")
            return {"ident": (data or {}).get("ident", ""), "token_verified": True}

        self.resume_registry.register(ResumeHandler("confirm", _confirm))
        self.resume_registry.register(ResumeHandler("cancel", _cancel))
        self.resume_registry.register(ResumeHandler("reply", _reply))
        if self.token_validator is not None:
            self.resume_registry.register(ResumeHandler("token", _token))

    # ── 事件落盘（调试用）──
    def _emit(self, session_id: str, event: dict) -> dict:
        if self.stream_log_path:
            os.makedirs(self.stream_log_path, exist_ok=True)
            with open(os.path.join(self.stream_log_path, f"{session_id}.sse.log"),
                      "a", encoding="utf-8") as f:
                f.write(f"event: {event.get('event', '')}\n"
                        f"data: {json.dumps(event.get('data', ''), ensure_ascii=False)}\n\n")
        return event

    async def _touch(self, session_id: str, redis) -> None:
        ttl = (self.session_timeout_minutes + 5) * 60
        await redis.setex(self.keys.last_active(session_id), ttl,
                          datetime.now(CHINA_TZ).isoformat())

    # ── 主入口：用户发消息 ──
    async def handle_message(self, session_id: str, message: str):
        redis = self.redis
        err = await self.persist.validate_session(session_id, redis)
        if err:
            yield self._emit(session_id, _ev("error", err))
            return

        lock = await redis.set(self.keys.lock(session_id), "1", nx=True, ex=120)
        if not lock:
            yield self._emit(session_id, _ev("error", "您上一条消息正在处理中，请稍候..."))
            return
        try:
            config = {"configurable": {"thread_id": session_id}}
            await self._touch(session_id, redis)
            await self.trace.record(session_id, {
                "type": "user_message", "content": message,
                "timestamp": datetime.now(CHINA_TZ).isoformat(),
            })

            # 中断中发消息 → 防御性取消检测（非前端客户端兜底）
            _cancelled = False
            state_raw = await redis.get(self.keys.state(session_id))
            if state_raw:
                sd = json.loads(state_raw)
                if sd.get("interrupt") in ("wait_confirm", "wait_token", "wait_reply"):
                    _cancelled = await self.cancel_detector.detect(message)
                    print(f"[runtime] cancel_detect('{message[:20]}') -> {_cancelled}")

            stream_queue: asyncio.Queue = asyncio.Queue()
            config["configurable"]["stream_queue"] = stream_queue
            input_state = {
                "messages": [{"role": "user", "content": message}],
                "session_id": session_id,
            }
            if _cancelled:
                input_state["_cancelled"] = True

            async def _run_graph():
                async for _ in self.graph.astream(input_state, config, stream_mode="updates"):
                    pass
            graph_task = asyncio.create_task(_run_graph())

            event_id = 0
            streamed = ""
            while not graph_task.done() or not stream_queue.empty():
                try:
                    text = await asyncio.wait_for(stream_queue.get(), timeout=self.stream_poll_seconds)
                    streamed += text
                    event_id += 1
                    yield self._emit(session_id, _ev("text", text, event_id))
                except asyncio.TimeoutError:
                    pass
            await graph_task

            final = await self.graph.aget_state(config, subgraphs=True)
            events, event_id, has_interrupt = await self._finalize(
                session_id, final, streamed, event_id,
                user_label=message, check_resurrect=True)
            for ev in events:
                yield ev
            event_id += 1
            yield self._emit(session_id, _ev("done", {"waiting": bool(has_interrupt)}, event_id))
        except Exception as e:
            print(f"[runtime] handle_message error: {e}")
            yield self._emit(session_id, _ev("error", "系统异常，请稍后重试"))
        finally:
            await redis.delete(self.keys.lock(session_id))

    # ── 中断恢复 ──
    async def resume(self, session_id: str, action: str, data: dict | None = None):
        redis = self.redis
        err = await self.persist.validate_session(session_id, redis)
        if err:
            yield self._emit(session_id, _ev("error", err))
            return

        lock = await redis.set(self.keys.lock(session_id), "1", nx=True, ex=120)
        if not lock:
            yield self._emit(session_id, _ev("error", "操作处理中，请稍候"))
            return
        try:
            handler = self.resume_registry.get(action)
            if handler is None:
                yield self._emit(session_id, _ev("error", f"未知操作: {action}"))
                return
            try:
                resume_value = await handler.build(redis, session_id, data or {})
            except ResumeRejected as e:
                yield self._emit(session_id, _ev("error", e.message))
                return

            config = {"configurable": {"thread_id": session_id}}
            await self._touch(session_id, redis)

            stream_queue: asyncio.Queue = asyncio.Queue()
            config["configurable"]["stream_queue"] = stream_queue

            async def _run_resume():
                async for _ in self.graph.astream(
                        Command(resume=resume_value), config, stream_mode="updates"):
                    pass
            graph_task = asyncio.create_task(_run_resume())

            event_id = 0
            streamed = ""
            while not graph_task.done() or not stream_queue.empty():
                try:
                    text = await asyncio.wait_for(stream_queue.get(), timeout=self.stream_poll_seconds)
                    streamed += text
                    event_id += 1
                    yield self._emit(session_id, _ev("text", text, event_id))
                except asyncio.TimeoutError:
                    pass
            await graph_task

            final = await self.graph.aget_state(config, subgraphs=True)
            user_label = f"[系统操作] {action}"
            if data and data.get("reply"):
                user_label = data["reply"]
            events, event_id, has_interrupt = await self._finalize(
                session_id, final, streamed, event_id,
                user_label=user_label, check_resurrect=False)
            for ev in events:
                yield ev
            event_id += 1
            yield self._emit(session_id, _ev("done", {"waiting": bool(has_interrupt)}, event_id))
        except Exception as e:
            print(f"[runtime] resume error: {e}")
            yield self._emit(session_id, _ev("error", "系统异常，请稍后重试"))
        finally:
            await redis.delete(self.keys.lock(session_id))

    # ── 统一收尾：去重补发 → 持久化 → 中断事件 → 反馈事件 ──
    async def _finalize(self, session_id: str, final, streamed: str, event_id: int,
                        user_label: str, check_resurrect: bool):
        """返回 (events, event_id, has_interrupt)；events 由调用方逐条 yield。"""
        redis = self.redis
        events: list[dict] = []
        new_entries = await new_assistant_texts(redis, self.keys.delivered(session_id), final, streamed)
        new_msgs = [text for _, text in new_entries]
        for text in new_msgs:
            event_id += 1
            events.append(self._emit(session_id, _ev("text", text, event_id)))

        full_text = streamed + "".join(new_msgs)
        if full_text:
            # 保存时关联 delivered 集合中的消息 ID（event_id），供调试工具反查
            entries = collect_assistant_entries(final)
            streamed_key = next((k for k, t in entries if t == streamed), None)
            to_save: list[str | tuple[str, str]] = []
            if streamed:
                to_save.append((streamed_key, streamed) if streamed_key else streamed)
            to_save.extend(new_entries)
            await self.persist.save_messages(session_id, user_label, to_save)

        has_interrupt = False
        if final and final.interrupts:
            ival = final.interrupts[0].value
            if isinstance(ival, dict):
                key = ival.get("sse_event", "")
                spec = self.event_registry.get(key)
                if spec is not None:
                    has_interrupt = True
                    snapshot = {"interrupt": spec.snapshot, "status": "waiting"}
                    if ival.get("ident") is not None:
                        snapshot["ident"] = ival.get("ident")
                    await redis.setex(self.keys.state(session_id), 900, json.dumps(snapshot))
                    event_id += 1
                    data = spec.data(ival) if spec.data else ival
                    events.append(self._emit(session_id, _ev(spec.event, data, event_id)))
                else:
                    # 未注册的中断 → 默认 wait_reply，message 以 text 事件下发
                    has_interrupt = True
                    msg = ival.get("message", "")
                    await redis.setex(self.keys.state(session_id), 900,
                                      json.dumps({"interrupt": "wait_reply", "status": "waiting"}))
                    if msg:
                        event_id += 1
                        events.append(self._emit(session_id, _ev("text", msg, event_id)))

        needs_fb = bool(final and final.values and final.values.get("needs_feedback"))
        if needs_fb:
            event_id += 1
            now_iso = datetime.now(CHINA_TZ).isoformat()
            await redis.setex(self.keys.state(session_id), 900,
                              json.dumps({"interrupt": "wait_feedback", "status": "waiting",
                                          "feedback_started": now_iso}))
            await redis.setex(self.keys.feedback_triggered(session_id), 300, "1")
            events.append(self._emit(session_id, _ev("feedback", "请为本次会话反馈", event_id)))
        elif not has_interrupt:
            if check_resurrect and await redis.get(self.keys.feedback_pending(session_id)):
                # 复活补弹反馈：超时结束的会话回来评上次
                await redis.delete(self.keys.feedback_pending(session_id))
                event_id += 1
                now_iso = datetime.now(CHINA_TZ).isoformat()
                await redis.setex(self.keys.state(session_id), 900,
                                  json.dumps({"interrupt": "wait_feedback", "status": "waiting",
                                              "feedback_started": now_iso}))
                await redis.setex(self.keys.feedback_triggered(session_id), 300, "1")
                events.append(self._emit(session_id, _ev("feedback", "请为本次会话反馈", event_id)))
            else:
                # 取消收尾 / 正常结束 → 清掉中断状态
                await redis.delete(self.keys.state(session_id))

        return events, event_id, has_interrupt

    # ── 会话状态查询 ──
    async def get_state(self, session_id: str) -> dict:
        redis = self.redis
        state_raw = await redis.get(self.keys.state(session_id))
        snapshot = json.loads(state_raw) if state_raw else None
        config = {"configurable": {"thread_id": session_id}}
        values, has_next = None, False
        try:
            final = await self.graph.aget_state(config)
            values = final.values if final else None
            has_next = bool(final and final.next)
        except Exception:
            pass
        return {
            "session_id": session_id,
            "snapshot": snapshot,
            "graph_has_next": has_next,
            "graph_values": values,
        }
