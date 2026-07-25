import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class ScrapeTaskStatus(str, enum.Enum):
    """爬虫任务状态"""
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"


class ScrapeTask(Base):
    """爬虫任务 ORM 模型 — 映射到 scrape_tasks 表"""

    __tablename__ = "scrape_tasks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    url: Mapped[str] = mapped_column(
        String(2048), nullable=False
    )
    # 待抓取的网页 URL — 最大 2048 字符

    status: Mapped[ScrapeTaskStatus] = mapped_column(
        SAEnum(ScrapeTaskStatus),
        default=ScrapeTaskStatus.pending,
        nullable=False
    )

    result_summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    # 结果摘要 — 完成时写入，失败时写入错误信息

    created_by: Mapped[str] = mapped_column(
        String(36), nullable=False
    )
    # 提交者 ID — 管理员用户 UUID

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # 完成时间 — completed 或 failed 时更新
