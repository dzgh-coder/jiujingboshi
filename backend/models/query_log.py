import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Boolean, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class QueryLog(Base):
    """查询日志 ORM 模型 — 映射到 query_logs 表 (用于统计和热度分析)"""

    __tablename__ = "query_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    user_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True
    )
    # 用户 ID — 未登录用户的查询为 None

    query: Mapped[str] = mapped_column(
        String(2000), nullable=False
    )
    # 原始查询文本 — 最长 2000 字符

    faq_hit: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    # 是否命中 FAQ 缓存 — True = 跳过完整 RAG 直接从缓存返回

    tokens_used: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    # 消耗的 LLM token 数 — FAQ 命中时为 0

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
