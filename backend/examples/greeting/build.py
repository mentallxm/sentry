"""装配 AgentRuntime — 业务方在此把所有依赖注入到一起。

build_runtime() 是唯一装配入口，示例/测试/服务全部复用它。
"""
from sentry.core.cancel import CancelDetector
from sentry.core.graph import BusinessSpec, build_graph
from sentry.core.llm_client import LLM
from sentry.core.memory import MemoryManager
from sentry.core.registry import ResumeRegistry
from sentry.keys import Keys
from sentry.redis_client import get_redis
from sentry.service.persist import Persist
from sentry.service.runtime import AgentRuntime
from sentry.service.trace import Trace
from examples.greeting.business import build_spec
from examples.greeting.events import build_event_registry


async def validate_demo_token(redis, data: dict) -> tuple[bool, str | None]:
    """演示令牌：固定 1234。真实业务替换为短信/邮箱验证。"""
    code = (data or {}).get("code", "")
    if code == "1234":
        return True, None
    return False, "令牌错误（演示令牌为 1234）"


async def build_runtime(*, llm=None, redis=None, keys=None, persist=None, trace=None,
                        spec: BusinessSpec | None = None, token_validator=None,
                        stream_log_path: str | None = None) -> AgentRuntime:
    llm = llm or LLM()
    redis = redis if redis is not None else await get_redis()
    keys = keys or Keys()
    memory = MemoryManager(llm)
    persist = persist or Persist(keys=keys)
    trace = trace or Trace(redis, keys)
    cancel_detector = CancelDetector(llm)
    token_validator = token_validator or validate_demo_token
    spec = spec or build_spec()
    event_registry = build_event_registry()
    resume_registry = ResumeRegistry()
    graph = build_graph(spec, llm, memory)

    return AgentRuntime(
        graph=graph,
        event_registry=event_registry,
        resume_registry=resume_registry,
        cancel_detector=cancel_detector,
        llm=llm,
        persist=persist,
        redis=redis,
        keys=keys,
        trace=trace,
        token_validator=token_validator,
        stream_log_path=stream_log_path,
    )
