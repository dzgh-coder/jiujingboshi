import uuid
from datetime import datetime
from sqlalchemy import String, Text, Integer, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


# ============================================================================
# ORM: KnowledgeItem — 知识块追踪 (PG中记录ES chunk的元数据状态)
# ============================================================================
# SQLAlchemy 2.0 Mapped + mapped_column 风格定义 ORM 模型。
# Base 是 db/base.py 中的 DeclarativeBase 子类，提供元数据管理。
# ============================================================================

class KnowledgeItem(Base):
    """对应 ES 中的一个 chunk。用于追踪 chunk 的元数据状态"""

    __tablename__ = "knowledge_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    # Mapped[str]: SQLAlchemy 2.0 类型注解 + mapped_column 定义数据库列参数

    document_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    # 所属文档 ID — 关联 knowledge_documents 表

    chunk_index: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    # 块在文档中的序号 — 从 0 开始

    chunk_text: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    # 块的文本内容 — 与 ES 中 chunk_text 字段保持同步

    es_doc_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True
    )
    # ES 中的对应文档 _id — 用于双向关联定位

    status: Mapped[str] = mapped_column(
        String(20), default="published", nullable=False
    )
    # 状态: published / removed

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    # server_default=func.now(): 数据库端自动填充时间戳 (CURRENT_TIMESTAMP)
