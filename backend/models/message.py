import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, JSON
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


# ============================================================================
# ORM: Message — 对话消息 (对话中的一条用户提问或AI回答)
# ============================================================================

class Message(Base):
    """消息 ORM 模型 — 映射到 messages 表"""

    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )

    conversation_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    # 所属对话 ID — "一对多"关系中此字段位于"多"的一侧

    role: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    # 消息角色: user=用户提问, assistant=AI 回答

    content: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    # 消息正文 — 用 Text (非 String) 因为 AI 回答可能很长

    sources: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )
    # 引用的知识来源 — 格式: [{"index": 1, "label": "茅台介绍.md"}, ...]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
