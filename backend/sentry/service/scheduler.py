"""后台调度器 — 会话超时 / 反馈超时 / 复活窗口清理。

asyncio.create_task 30s 轮询，有意的不精确设计（避免高频轮询）。
"""
import asyncio
import json
from datetime import datetime, timedelta
from sentry.config import CHINA_TZ, settings


class Scheduler:
    _task: asyncio.Task | None = None

    def __init__(self, redis, keys, persist, trace,
                 interval_seconds: int | None = None,
                 session_timeout_minutes: int | None = None,
                 feedback_timeout_seconds: int | None = None,
                 resurrection_window_minutes: int | None = None):
        self.redis = redis
        self.keys = keys
        self.persist = persist
        self.trace = trace
        self.interval_seconds = interval_seconds or settings.scheduler_interval_seconds
        self.session_timeout_minutes = session_timeout_minutes or settings.session_timeout_minutes
        self.feedback_timeout_seconds = feedback_timeout_seconds or settings.feedback_timeout_seconds
        self.resurrection_window_minutes = resurrection_window_minutes or settings.resurrection_window_minutes

    async def start(self) -> None:
        self._task = asyncio.create_task(self._run_loop())
        print(f"[Scheduler] started, checking every {self.interval_seconds}s")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        print("[Scheduler] stopped")

    async def _run_loop(self) -> None:
        while True:
            try:
                await self._check_session_timeout()
                await self._check_feedback_timeout()
                await self._clean_resurrection_window()
            except Exception as exc:
                print(f"[Scheduler] cycle error: {exc}")
            await asyncio.sleep(self.interval_seconds)

    async def _check_session_timeout(self) -> None:
        """session 无消息超时 → 结束会话 + 设置复活窗口。"""
        redis = self.redis
        keys = await redis.keys(self.keys.last_active("*"))
        cutoff = (datetime.now(CHINA_TZ) - timedelta(minutes=self.session_timeout_minutes)).isoformat()
        print(f"[Scheduler] checking {len(keys)} sessions, cutoff={cutoff}")

        for key in keys:
            session_id = key.decode().split(":")[-1]
            last_active = await redis.get(key)
            if not last_active:
                continue
            if last_active.decode() >= cutoff:
                continue

            # 中断中的会话不判超时
            state_raw = await redis.get(self.keys.state(session_id))
            if state_raw:
                state = json.loads(state_raw)
                if state.get("interrupt"):
                    continue

            now_iso = datetime.now(CHINA_TZ).isoformat()
            await self.persist.mark_completed(session_id)
            print(f"[Scheduler] {session_id[:12]} timed out ({self.session_timeout_minutes}min)")
            await redis.setex(self.keys.resurrect(session_id),
                              self.resurrection_window_minutes * 60, now_iso)
            await self.trace.archive(session_id)
            await redis.delete(key)

    async def _check_feedback_timeout(self) -> None:
        """反馈弹窗超时未操作 → 标记 timeout。"""
        redis = self.redis
        keys = await redis.keys(self.keys.state("*"))
        for key in keys:
            state_raw = await redis.get(key)
            if not state_raw:
                continue
            state = json.loads(state_raw)
            if state.get("interrupt") != "wait_feedback":
                continue
            started = state.get("feedback_started")
            if not started:
                continue
            elapsed = (datetime.now(CHINA_TZ) - datetime.fromisoformat(started)).total_seconds()
            if elapsed < self.feedback_timeout_seconds:
                continue

            session_id = key.decode().split(":")[-1]
            await self.persist.save_feedback(session_id, None, None, status="timeout")
            await self.trace.archive(session_id)
            await redis.delete(key)
            now_iso = datetime.now(CHINA_TZ).isoformat()
            await redis.setex(self.keys.feedback_done(session_id),
                              self.resurrection_window_minutes * 60, now_iso)
            print(f"[Scheduler] {session_id[:12]} feedback timed out ({self.feedback_timeout_seconds}s)")

    async def _clean_resurrection_window(self) -> None:
        """复活窗口过期 → 正式归档 session。"""
        redis = self.redis
        keys = await redis.keys(self.keys.feedback_done("*"))
        cutoff = (datetime.now(CHINA_TZ) - timedelta(minutes=self.resurrection_window_minutes)).isoformat()
        for key in keys:
            done = await redis.get(key)
            if not done:
                continue
            if done.decode() >= cutoff:
                continue
            session_id = key.decode().split(":")[-1]
            await self.persist.mark_archived(session_id)
            await redis.delete(key)
            print(f"[Scheduler] {session_id[:12]} resurrection window closed ({self.resurrection_window_minutes}min)")
