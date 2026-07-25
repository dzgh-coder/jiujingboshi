import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class AuditLog(Base):
    """审核日志 ORM 模型 — 映射到 audit_logs 表 (不可变审计记录)"""

    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    contribution_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    # 被审核的贡献 ID — 有索引方便按贡献查审核历史

    action: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    # 操作类型: approve (通过) | reject (驳回) | edit (修改后通过)

    reviewer_id: Mapped[str] = mapped_column(
        String(36), nullable=False
    )
    # 审核人 ID — 管理员用户 UUID

    reason: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    # 操作原因 — approve 时可能为空，reject 时必须提供

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
