import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class DocumentStatus(str, enum.Enum):
    published = "published"
    removed = "removed"


class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    author: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)  # prebuilt | scraped | user_upload
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    alcohol_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    status: Mapped[DocumentStatus] = mapped_column(SAEnum(DocumentStatus), default=DocumentStatus.published, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    doc_metadata: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    chunk_count: Mapped[int] = mapped_column(default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
