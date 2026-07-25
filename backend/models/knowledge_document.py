import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


# ============================================================================
# ORM: KnowledgeDocument — 知识文档 (已入库的文档元数据)
# ============================================================================
# KnowledgeDocument 是贡献通过审核后的正式知识条目。
# 源数据在 PostgreSQL，检索数据 (chunks) 在 ES。
# ============================================================================

class DocumentStatus(str, enum.Enum):
    """知识文档状态"""
    published = "published"
    removed = "removed"


class KnowledgeDocument(Base):
    """知识文档 ORM 模型 — 映射到 knowledge_documents 表"""

    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    title: Mapped[str] = mapped_column(
        String(500), nullable=False
    )
    # 文档标题

    author: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    # 作者 — 可选，爬取文档可能没有作者信息

    source_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    # 来源类型: prebuilt (预置) | scraped (抓取) | user_upload (用户上传)

    source_url: Mapped[str | None] = mapped_column(
        String(2048), nullable=True
    )
    # 来源 URL — 爬取文档的原始链接

    alcohol_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )
    # 酒类类型: baijiu / wine / beer / whisky / sake / spirits

    category: Mapped[str] = mapped_column(
        String(200), nullable=False, index=True
    )
    # 知识分类: brewing / tasting / history / brand 等

    status: Mapped[DocumentStatus] = mapped_column(
        SAEnum(DocumentStatus),
        default=DocumentStatus.published,
        nullable=False
    )
    # 文档状态 — published (正常) / removed (软删除)

    summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    # 文档摘要 (从文档前 3 段截取)

    doc_metadata: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )
    # 额外元数据 (JSON) — 灵活字段，存储非固定 schema 信息

    chunk_count: Mapped[int] = mapped_column(
        default=0, nullable=False
    )
    # 包含的文本块数量 — 从 ES 索引进度反推

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
