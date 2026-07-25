# ============================================================================
# 模块: models/query_log.py — 查询日志 ORM 模型 (统计分析用)
# ============================================================================
# 【功能】记录每次用户查询的元数据，用于统计分析和热度追踪。
#         不存储回答全文 (回答存储在 messages 表中)。
#
# 【原理】查询日志是"埋点数据"而非业务数据:
#   1. 统计分析: 哪些问题被问得最多? (Query Heat)
#   2. 系统优化: FAQ 命中率是多少? 哪些问题没被缓存到?
#   3. 用户行为: 用户在搜索什么分类的知识?
#   4. Token 用量: 每天消耗了多少 LLM tokens?
#
# 【与 Message 表的区别】
#   - Message: 存储对话的全内容 (问题 + 回答全文) — 用于对话历史展示
#   - QueryLog: 只存查询元数据 (不存回答) — 用于统计聚合查询
#   两者分开的好处: 统计分析不需要读取 Message 的大文本内容，性能更好
#
# 【FAQ 命中追踪】
#   faq_hit=True 表示此查询被 Redis 语义缓存命中，跳过完整 RAG 流程。
#   faq_hit_rate = (hit 次数 / 总查询次数) × 100%
#   这是衡量缓存策略有效性的核心指标。
#
# 【引用】
#   - 被 api/public/chat.py 在每次对话结束时写入
#   - 被 analytics_service.py 用于统计分析查询
#   - 被 api/public/knowledge.py 的 hot FAQ 接口用于查询热度榜
#
# 【技术栈】SQLAlchemy 2.0 + Boolean/Integer 类型
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Boolean, Integer, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class QueryLog(Base):
    """查询日志 ORM 模型 — 映射到 query_logs 表 (用于统计和热度分析)

    【逻辑】只记录查询行为本身，不存储完整的 AI 回答。
           与 messages 表互补: Message 存对话内容，QueryLog 存统计元数据。
           这是一种"关注点分离"的设计: 对话系统和统计系统操作不同的表。
    """
    __tablename__ = "query_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    """日志主键 — UUID v4"""

    user_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True
    )
    """用户 ID — 已登录用户必填，未登录访客为 None
       【用途】按用户维度统计查询行为 (如 "用户A 最常查询什么")"""

    query: Mapped[str] = mapped_column(
        String(2000), nullable=False
    )
    """原始查询文本 — 最长 2000 字符 (覆盖绝大多数用户输入)
       【用途】GROUP BY query 实现热度统计:
              "茅台" 被搜了 100 次，"五粮液" 被搜了 80 次"""

    faq_hit: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    """是否命中 FAQ 语义缓存 — True = 跳过了完整 RAG 流程直接从缓存返回
       【用途】计算 FAQ 命中率: hit_count / total_count
              命中率高 → 缓存策略有效 → 节省 LLM 成本"""

    tokens_used: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    """消耗的 LLM token 数 — FAQ 命中时为 0 (没有调用 LLM)
       【用途】监控 API 使用量、成本估算、异常检测 (如 token 用量突然暴增)
       【注意】这里记录的是输出 token 数，不含输入 token"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    """查询时间 — 用于按时间段统计 (今日/本周/本月查询量)"""
