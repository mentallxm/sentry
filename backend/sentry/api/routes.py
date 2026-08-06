"""通用端点工厂 — 基于 AgentRuntime 一键挂载 REST/SSE 端点。

build_router(runtime) 返回 FastAPI APIRouter，业务方 include_router 即可。
SSE 端点走标准 SSE 协议；非 SSE 端点统一 {code,message,data,trace_id} 格式。
"""
from datetime import datetime
from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import select
from sentry.api.sse import sse_stream
from sentry.config import CHINA_TZ, settings
from sentry.database import async_session_factory
from sentry.keys import Keys
from sentry.models.message import Message
from sentry.models.session import AgentSession
from sentry.models.feedback import FeedbackStatus
from sentry.service.persist import Persist


class CreateSessionRequest(BaseModel):
    pass


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)


class ResumeRequest(BaseModel):
    action: str = Field(..., min_length=1)
    data: dict | None = None


class FeedbackRequest(BaseModel):
    score: int = Field(..., ge=1, le=5)
    comment: str | None = None


class TokenCheckRequest(BaseModel):
    ident: str
    code: str


def _ok(data=None, message: str = "ok", trace_id: str = "") -> dict:
    return {"code": 0, "message": message, "data": data, "trace_id": trace_id}


def _error(code: int, message: str, trace_id: str = "") -> dict:
    return {"code": code, "message": message, "data": None, "trace_id": trace_id}


def build_router(runtime, *, persist: Persist | None = None, prefix: str = "/api"):
    router = APIRouter(prefix=prefix)
    persist = persist or Persist()
    keys: Keys = runtime.keys

    @router.post("/session")
    async def create_session():
        async with persist.db_factory() as db:
            s = AgentSession()
            db.add(s)
            await db.commit()
            return _ok(data={"session_id": s.id, "status": "active"})

    # ── SSE 流式接口（不走统一格式）──
    @router.post("/chat/{session_id}")
    async def chat(session_id: str, req: ChatRequest):
        return sse_stream(runtime.handle_message(session_id, req.message))

    @router.post("/chat/{session_id}/resume")
    async def resume_chat(session_id: str, req: ResumeRequest):
        return sse_stream(runtime.resume(session_id, req.action, req.data))

    # ── 非 SSE 接口 ──
    @router.post("/feedback/{session_id}")
    async def submit_feedback(session_id: str, req: FeedbackRequest):
        await persist.save_feedback(session_id, req.score, req.comment, FeedbackStatus.rated)
        redis = runtime.redis
        await redis.delete(keys.state(session_id))
        await redis.delete(keys.feedback_triggered(session_id))
        now_iso = datetime.now(CHINA_TZ).isoformat()
        await redis.setex(keys.feedback_done(session_id),
                          settings.resurrection_window_minutes * 60, now_iso)
        await runtime.trace.archive(session_id)
        return _ok(message="反馈已提交")

    @router.get("/session/{session_id}/state")
    async def get_session_state(session_id: str):
        return _ok(data=await runtime.get_state(session_id))

    @router.get("/session/{session_id}/messages")
    async def get_messages(session_id: str, limit: int = 50, offset: int = 0):
        async with persist.db_factory() as db:
            result = await db.execute(
                select(Message).where(Message.session_id == session_id)
                .order_by(Message.created_at).limit(limit).offset(offset)
            )
            msgs = result.scalars().all()
        data = [{"id": m.id, "role": m.role, "content": m.content, "event_id": m.event_id}
                for m in msgs]
        return _ok(data=data)

    if getattr(runtime, "token_validator", None) is not None:
        @router.post("/token/check")
        async def token_check(req: TokenCheckRequest):
            ok, err = await runtime.token_validator(
                runtime.redis, {"ident": req.ident, "code": req.code})
            if not ok:
                return _error(40001, err or "令牌错误")
            return _ok(data={"success": True})

    return router
