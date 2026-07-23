import uuid
from datetime import datetime
from sqlalchemy import String, Text, Integer, Float, DateTime, func, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class ContributionStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ContributionSourceType(str, enum.Enum):
    user_submit_text = "user_submit_text"
    user_submit_doc = "user_submit_doc"
    scraped = "scraped"


class Contribution(Base):
    __tablename__ = "contributions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    contributor_id: Mapped[str] = mapped_column(String(36), ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(200), nullable=False)
    references: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[ContributionSourceType] = mapped_column(SAEnum(ContributionSourceType), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    status: Mapped[ContributionStatus] = mapped_column(SAEnum(ContributionStatus), default=ContributionStatus.pending, nullable=False, index=True)
    auto_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    auto_verdict: Mapped[str | None] = mapped_column(String(50), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewer_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("users.id"), nullable=True)
    knowledge_document_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
