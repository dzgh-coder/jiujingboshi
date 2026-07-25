# ============================================================================
# 模块: models/conversation.py — 对话会话 ORM 模型
# ============================================================================
# 【功能】定义多轮对话会话的数据表结构。每个对话会话包含多条消息。
#
# 【原理】对话会话 (Conversation) 是 Message 的"容器":
#   1. 用户发起新对话 → 创建 Conversation 记录 (title 默认 "新对话")
#   2. 用户在对话中提问 → 创建 Message 记录 (conversation_id = 当前对话ID)
#   3. 前端对话列表 → 按 user_id 查询所有 Conversation 并按时间排序
#   4. 前端加载对话详情 → 按 conversation_id 查询所有 Message
#
# 【数据流】
#   POST /api/chat (无 conversation_id) → 创建 Conversation + 第一条 Message
#   POST /api/chat (有 conversation_id) → 追加 Message 到已有 Conversation
#   GET /api/conversations → 按 user_id + created_at DESC 分页
#
# 【title 字段的生成逻辑】
#   新对话时 title = 用户第一条消息的前 100 字符。
#   这是一个简单的启发式标题 (如 "茅台酒是什么香型？")。
#   未来可以用 LLM 自动生成更简洁的标题。
#
# 【引用】
#   - 被 api/public/chat.py 在对话创建时使用
#   - 被 models/__init__.py 导入以确保 Base.metadata 注册完整
#
# 【技术栈】SQLAlchemy 2.0 Mapped 类型注解 + UUID 主键
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class Conversation(Base):
    """对话会话 ORM 模型 — 映射到 conversations 表

    【逻辑】每个 Conversation 对应一次完整的多轮对话。
           可以理解为一个"聊天窗口"或"会话历史"。
           用户可以有多个 Conversation (对应多个聊天话题)。
    """
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    """对话主键 — UUID v4, 全局唯一"""

    user_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    """用户 ID — 关联 users 表，标识对话属于哪个用户
       【索引】有索引 — "查某用户的所有对话"是对话列表页的核心查询
       【无外键约束】为了简化设计使用了逻辑关联而非 FOREIGN KEY"""

    title: Mapped[str] = mapped_column(
        String(500), default="新对话", nullable=False
    )
    """对话标题 — 取第一条用户消息的前 100 字符截断
       【显示位置】前端对话列表中的标题
       【默认值】"新对话" — 创建对话时若无可提取的标题则使用此值"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    """对话创建时间 — 数据库端自动填充 (CURRENT_TIMESTAMP)
       【用途】对话列表按时间倒序排列 (最新的对话在上面)
       【时区】timezone=True — 使用 TIMESTAMPTZ 而非 TIMESTAMP
              确保 UTC 时间与用户本地时间的正确转换"""
