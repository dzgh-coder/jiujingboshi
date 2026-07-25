import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


# ============================================================================
# ORM: Conversation — 对话会话 (一次完整的多轮对话)
# ============================================================================

class Conversation(Base):
    """对话会话 ORM 模型 — 映射到 conversations 表"""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    user_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    # 用户 ID — 关联 users 表，有索引用于按用户查对话列表

    title: Mapped[str] = mapped_column(
        String(500), default="新对话", nullable=False
    )
    # 对话标题 — 通常取第一条消息前 100 字符截断

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
