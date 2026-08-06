"""Sentry 运行时配置 — pydantic-settings 读取 .env 与环境变量。

所有配置项统一 `SENTRY_` 前缀，与业务配置完全隔离。
"""
from datetime import timezone, timedelta
from pydantic_settings import BaseSettings, SettingsConfigDict

CHINA_TZ = timezone(timedelta(hours=8))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore",
        env_prefix="SENTRY_",
    )

    # LLM
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-v4-pro"

    # 数据存储
    mysql_url: str = "mysql+asyncmy://root:cs123456@localhost:3306/sentry"
    redis_url: str = "redis://localhost:6379/0"

    # Redis key 统一前缀（命名空间）
    key_prefix: str = "sentry"

    # 会话生命周期
    session_timeout_minutes: int = 15
    resurrection_window_minutes: int = 30
    feedback_timeout_seconds: int = 120
    scheduler_interval_seconds: int = 30

    # 流式轮询间隔
    stream_poll_seconds: float = 0.05

    # 记忆压缩
    memory_max_messages: int = 20
    memory_keep_recent: int = 10

    # 调试：SSE 事件流落盘目录（空 = 不落盘）
    stream_log_path: str = ""


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


settings = get_settings()
