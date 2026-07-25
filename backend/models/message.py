# ============================================================================
# 模块: models/message.py — 对话消息 ORM 模型
# ============================================================================
# 【功能】定义多轮对话中每条消息的数据表结构 (用户提问 + AI 回答)。
#
# 【原理】Conversation 与 Message 的"一对多"关系:
#   1. Conversation: 一次完整的对话会话 (如 "我今天和酒经博士聊了10轮")
#   2. Message: 会话中的单条消息 (每轮包含 1 条 user + 1 条 assistant)
#   3. 外键: conversation_id 在 Message 侧 (多的一侧)
#   4. 查询: "某对话的所有消息" = SELECT * FROM messages WHERE conversation_id = ?
#
# 【为什么分开存储 Conversation 和 Message】
#   - 对话列表页只需要 Conversation 的摘要信息 (标题、时间)
#   - 进入对话详情才加载所有 Message (按需加载)
#   - 分表避免了"查对话列表时加载所有消息"的性能问题
#
# 【角色 (role) 约定】
#   - user: 用户发送的问题
#   - assistant: AI 生成的回答
#   这与 OpenAI Chat Completion API 的角色命名一致
#
# 【sources 字段】
#   每条 assistant 消息可以带引文来源:
#   [{"index": 1, "label": "茅台酿造工艺.md"}, {"index": 2, "label": "白酒香型介绍.md"}]
#   前端在消息气泡下方渲染引文卡片
#
# 【引用】
#   - 被 api/public/chat.py 在对话中创建新消息记录
#   - 被 models/__init__.py 导入以确保 Base.metadata 注册完整
#
# 【技术栈】SQLAlchemy 2.0 + PostgreSQL JSON 类型 (存储 sources 列表)
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, JSON
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class Message(Base):
    """消息 ORM 模型 — 映射到 messages 表

    【逻辑】每条记录代表对话中的一次问答交互:
           用户问 (role=user) → 系统答 (role=assistant) → 用户再问 → ...
           通过 conversation_id 串联为完整对话流
    """
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    """消息主键 — UUID v4, 全局唯一"""

    conversation_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    """所属对话 ID — 建立 Conversation 与 Message 的"一对多"关系
       【索引】有索引 — "查某个对话的所有消息"是高频操作"""

    role: Mapped[str] = mapped_column(
        String(20), nullable=False
    )
    """消息角色 — user (用户提问) / assistant (AI 回答)
       【来源】约定与 OpenAI Chat Completion API 的 role 字段一致
       【长度】20 字符足够存储这两个值，也兼容未来扩展"""

    content: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    """消息正文 — 使用 Text 类型而非 String，因为:
       - AI 回答可能很长 (几百到几千字)
       - String 需要指定最大长度，Text 无长度限制 (PG 中映射为 TEXT 类型)
       - 用户问题通常较短但 AI 回答需要足够空间"""

    sources: Mapped[list | None] = mapped_column(
        JSON, nullable=True
    )
    """引用的知识来源 — 仅 assistant 消息有此字段
       【格式】[{"index": 1, "label": "茅台酿造工艺.md"}, ...]
       【类型】JSON — PostgreSQL 原生 JSON 类型，可以存储结构化列表
       【可选】user 消息此字段为 None"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    """消息发送时间 — 数据库端自动填充 (CURRENT_TIMESTAMP)
       【原理】server_default 保证不管通过什么方式插入，时间戳都会自动生成"""
