import uuid
import enum
from datetime import datetime
from sqlalchemy import String, DateTime, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from sentry.config import CHINA_TZ
from sentry.models import Base


class AgentSessionStatus(str, enum.Enum):
    active = "active"
    awaiting_feedback = "awaiting_feedback"
    completed = "completed"
    archived = "archived"


class AgentSession(Base):
    __tablename__ = "agent_sessions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status: Mapped[AgentSessionStatus] = mapped_column(
        SAEnum(AgentSessionStatus), default=AgentSessionStatus.active
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(CHINA_TZ))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
