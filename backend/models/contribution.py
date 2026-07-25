import uuid
from datetime import datetime
from sqlalchemy import String, Text, Float, DateTime, func, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


# ============================================================================
# ORM: Contribution — 知识贡献 (用户提交和爬虫抓取的待审核内容)
# ============================================================================
# 审核流程: pending → LLM 自动初筛 → 管理员人工审核 → approved/rejected
# ============================================================================

class ContributionStatus(str, enum.Enum):
    """贡献审核状态"""
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class ContributionSourceType(str, enum.Enum):
    """贡献来源类型"""
    user_submit_text = "user_submit_text"
    user_submit_doc = "user_submit_doc"
    scraped = "scraped"


class Contribution(Base):
    """知识贡献 ORM 模型 — 映射到 contributions 表"""

    __tablename__ = "contributions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    contributor_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=False, index=True
    )
    # 贡献者 ID — 外键关联 users 表

    title: Mapped[str] = mapped_column(
        String(500), nullable=False
    )
    # 贡献标题

    content: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    # 贡献正文 — Text 类型无长度限制

    category: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    # 知识分类

    references: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    # 参考文献 — 用户提供的引用来源

    source_type: Mapped[ContributionSourceType] = mapped_column(
        SAEnum(ContributionSourceType), nullable=False
    )
    # 来源类型: user_submit_text / user_submit_doc / scraped

    source_url: Mapped[str | None] = mapped_column(
        String(2048), nullable=True
    )
    # 来源 URL — 爬虫抓取的原始链接

    status: Mapped[ContributionStatus] = mapped_column(
        SAEnum(ContributionStatus),
        default=ContributionStatus.pending,
        nullable=False,
        index=True
    )
    # 审核状态 — pending/approved/rejected

    auto_score: Mapped[float | None] = mapped_column(
        Float, nullable=True
    )
    # LLM 自动评分 (0-100) — LLM 初筛时自动赋值

    auto_verdict: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    # LLM 自动判定: "建议通过" / "建议驳回"

    reject_reason: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    # 驳回原因 — 管理员驳回时填写，用户可见

    reviewer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id"), nullable=True
    )
    # 审核人 ID — 外键关联 users 表

    knowledge_document_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True
    )
    # 审核通过后创建的 KnowledgeDocument ID — 用于追溯

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 审核时间 — approved 或 rejected 时更新
