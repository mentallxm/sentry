"""异步 SQLAlchemy engine + session factory。"""
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sentry.config import settings

engine = create_async_engine(
    settings.mysql_url,
    echo=False,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,       # 借出前探测连接活性，死连接自动丢弃并重建（防止 2013 Lost connection）
    pool_recycle=3600,        # 连接存活超过 1h 强制回收，低于 MySQL wait_timeout(8h)
    connect_args={"read_timeout": 5},  # asyncmy 读超时：连接失效时快速失败而非永久挂起
)
async_session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db() -> AsyncSession:
    async with async_session_factory() as session:
        try:
            yield session
        finally:
            await session.close()
