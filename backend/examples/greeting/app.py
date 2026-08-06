"""greeting 示例 FastAPI app — 一键启动。

启动前确保 MySQL 有 sentry 库、Redis 在运行、.env 已配置。
启动：uvicorn examples.greeting.app:app --port 8000
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sentry.api.routes import build_router
from sentry.database import engine
from sentry.models import Base
from sentry.service.scheduler import Scheduler
from examples.greeting.build import build_runtime


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    runtime = await build_runtime()
    app.include_router(build_router(runtime))
    app.state.runtime = runtime
    scheduler = Scheduler(runtime.redis, runtime.keys, runtime.persist, runtime.trace)
    await scheduler.start()
    app.state.scheduler = scheduler
    yield
    await scheduler.stop()


app = FastAPI(title="Sentry 问候 Agent 示例", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
async def health():
    return {"status": "ok", "service": "sentry-greeting-example"}
