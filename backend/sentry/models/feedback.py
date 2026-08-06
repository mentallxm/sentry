import uuid
import enum
from datetime import datetime
from sqlalchemy import String, DateTime, Integer, Text, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from sentry.config import CHINA_TZ
from sentry.models import Base


class FeedbackStatus(str, enum.Enum):
    rated = "rated"
    timeout = "timeout"
    skipped = "skipped"


class Feedback(Base):
    __tablename__ = "agent_feedback"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[FeedbackStatus] = mapped_column(SAEnum(FeedbackStatus), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(CHINA_TZ))
