# ============================================================================
# 模块: models/knowledge_item.py — 知识块追踪 ORM 模型
# ============================================================================
# 【功能】在 PostgreSQL 中记录 ES 中每个 chunk 的元数据状态。
#         这是 ES (检索) 和 PG (状态管理) 之间的"双写"桥梁。
#
# 【原理】为什么要双写 ES 和 PostgreSQL?
#   1. ES 擅长搜索但不擅长事务管理 — 不能用 ES 做状态机
#   2. PostgreSQL 擅长状态管理 (published/removed) 和关联查询
#   3. KnowledgeItem 记录每个 chunk 的"身份信息":
#      - 属于哪个文档 (document_id)
#      - 在文档中的位置 (chunk_index)
#      - 对应的 ES 文档 ID (es_doc_id)
#   4. 当 ES 索引发生变更时，通过 es_doc_id 找到 PG 中的对应记录进行状态同步
#
# 【逻辑】
#   - 每次 ingest pipeline 写入 ES 时，同步写入一条 KnowledgeItem 记录
#   - 文档被软删除时，对应的所有 KnowledgeItem 状态变为 removed
#   - es_doc_id 形成 "PG → ES" 的单向引用 (PG 不存储向量，ES 不存储业务状态)
#
# 【引用】
#   - 被 knowledge_service.py 用于查询知识块列表
#   - 被 ingest/embedder.py 写入新的 chunk 记录
#
# 【技术栈】SQLAlchemy 2.0 Mapped + mapped_column 声明式类型风格
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, Text, Integer, DateTime, func
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base


class KnowledgeItem(Base):
    """对应 ES 中的一个 chunk — 在 PG 中追踪 chunk 的元数据状态

    【原理】PG 和 ES 的"双写"设计:
      - ES 存储 chunk 的文本 + 向量 (用于检索)
      - PG 存储 chunk 的元数据 (用于状态管理和关联查询)
      - 两者通过 es_doc_id 关联 (PG → ES 的单向引用)
    """

    __tablename__ = "knowledge_items"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    """主键 — UUID v4

    【原理】Mapped[str] 是 SQLAlchemy 2.0 的类型注解风格。
            mapped_column(...) 定义数据库列的约束和参数。
            两者配合替代了旧的 `= Column()` 写法。"""

    document_id: Mapped[str] = mapped_column(
        String(36), nullable=False, index=True
    )
    """所属文档 ID — 关联 knowledge_documents 表
       【索引】有索引 — 按文档查询所有块的性能优化"""

    chunk_index: Mapped[int] = mapped_column(
        Integer, nullable=False
    )
    """块在文档中的序号 — 从 0 开始递增
       【用途】用于按原始顺序重建文档"""

    chunk_text: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    """块的文本内容 — 与 ES 中 chunk_text 字段保持同步
       【类型】Text — 无长度限制,兼容长文本块"""

    es_doc_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True
    )
    """ES 中的对应文档 _id — 形成 PG → ES 的关联
       【唯一】每个 chunk 在 ES 中只有一个对应文档
       【可选】为 None 表示尚未写入 ES"""

    status: Mapped[str] = mapped_column(
        String(20), default="published", nullable=False
    )
    """状态: published (可检索) / removed (已下架)
       【逻辑】与文档的软删除同步"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    """创建时间 — 数据库端自动填充 (CURRENT_TIMESTAMP)
       【原理】server_default=func.now() 确保 SQL 层的时戳一致性"""
