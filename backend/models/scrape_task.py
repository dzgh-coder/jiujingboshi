import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class ScrapeTaskStatus(str, enum.Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class ScrapeTask(Base):
    __tablename__ = "scrape_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[ScrapeTaskStatus] = mapped_column(SAEnum(ScrapeTaskStatus), default=ScrapeTaskStatus.pending, nullable=False)
    result_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
