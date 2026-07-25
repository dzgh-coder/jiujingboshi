# ============================================================================
# 模块: models/knowledge_document.py — 知识文档 ORM 模型
# ============================================================================
# 【功能】定义已入库知识文档的数据表结构。每个通过审核的文档在此有一条记录。
#
# 【原理】文档与块的"一对多"关系:
#   1. KnowledgeDocument 是父级 — 代表一篇完整的文档 (如 "茅台酿造工艺.md")
#   2. KnowledgeItem 是子级 — 代表该文档被切分后的每个文本块
#   3. 两者的桥接字段: document_id (在 KnowledgeItem 侧)
#   4. 检索在 ES 中做 (chunks 索引), 文档元数据在 PG 中管理
#
# 【数据流】
#   文档入库 → KnowledgeDocument (PG) + chunks (ES) 同时写入
#   文档被检索 → ES chunks 命中 → 通过 document_id 回查 PG 获取完整元数据
#
# 【字段说明】
#   - source_type: 区分三种知识来源 (预置/抓取/用户上传)
#   - alcohol_type + category: 分类系统，前端据此构建导航树和过滤
#   - doc_metadata: JSON 灵活字段，存放非固定结构的信息 (避免频繁 DDL)
#   - chunk_count: 冗余字段，避免每次查询都要 JOIN/COUNT
#
# 【引用】
#   - 被 knowledge_service.py 用于 CRUD 和分类树计数
#   - 被 analytics_service.py 用于覆盖面统计
#   - 被 ingest pipeline 在入库时创建新记录
#
# 【技术栈】SQLAlchemy 2.0 + PostgreSQL JSON 类型 + Enum 枚举
# ============================================================================

import uuid
from datetime import datetime
from sqlalchemy import String, Text, DateTime, func, Enum as SAEnum, JSON
from sqlalchemy.orm import Mapped, mapped_column
from backend.db.base import Base
import enum


class DocumentStatus(str, enum.Enum):
    """知识文档状态枚举

    【原理】继承 str + enum.Enum 双重继承 (类似 Java 的 String Enum):
      - 比较灵活: DocumentStatus.published == "published" 为 True
      - 类型安全: 不能赋值为 "draft" 等未定义值
      - 数据库存储: SAEnum 自动将枚举值转为字符串存入 PG
    """
    published = "published"   # 已发布 — 可被检索和搜索
    removed = "removed"       # 已下架 — 软删除, 数据保留但不对外


class KnowledgeDocument(Base):
    """知识文档 ORM 模型 — 映射到 knowledge_documents 表

    【逻辑】这是一个"主表" — 每个通过审核的知识条目在此有一条记录。
            对应的文本块存储在 ES jjb_chunks 索引中。
            PG 管理元数据 (标题/作者/分类/状态), ES 管理可搜索内容。
    """
    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    """文档主键 — UUID v4 (36字符), 分布式安全, 不暴露文档数量"""

    title: Mapped[str] = mapped_column(
        String(500), nullable=False
    )
    """文档标题 — 最长 500 字符, 前端列表和搜索结果显示"""

    author: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )
    """作者 — 可选字段 (爬取文档可能缺少作者信息)"""

    source_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    """来源类型 — prebuilt(预置种子数据) | scraped(爬虫抓取) | user_upload(用户上传)
       【用途】管理端可按来源类型筛选, 统计分析来源分布"""

    source_url: Mapped[str | None] = mapped_column(
        String(2048), nullable=True
    )
    """来源 URL — 爬虫抓取的原始网页链接, 预置数据为空"""

    alcohol_type: Mapped[str] = mapped_column(
        String(50), nullable=False, index=True
    )
    """酒类类型 — baijiu / wine / beer / whisky / sake / spirits
       【索引】有索引 — 按酒类筛选是高频操作"""

    category: Mapped[str] = mapped_column(
        String(200), nullable=False, index=True
    )
    """知识分类 — brewing(酿造) / tasting(品鉴) / history(历史) / brand(品牌) 等
       【索引】有索引 — 按分类筛选是高频操作"""

    status: Mapped[DocumentStatus] = mapped_column(
        SAEnum(DocumentStatus),
        default=DocumentStatus.published,
        nullable=False
    )
    """文档状态 — published (正常展示) / removed (软删除, 不可检索)
       【原理】软删除而非硬删除: 数据可恢复 + 保留审计轨迹"""

    summary: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    """文档摘要 — 从文档前 3 段截取前 200 字符, 用于文档列表预览
       【生成时机】ingest pipeline 入库时自动生成 (_build_summary 函数)"""

    doc_metadata: Mapped[dict | None] = mapped_column(
        JSON, nullable=True
    )
    """额外元数据 (JSON 类型) — 灵活存储非固定 schema 的信息
       【原理】PostgreSQL JSON 列允许存储任意结构的键值对。
              避免为每一种新的元数据需求添加数据库列 (DDL 变更)。
              例如: {"publisher": "XX出版社", "isbn": "xxx", "language": "zh"}"""

    chunk_count: Mapped[int] = mapped_column(
        default=0, nullable=False
    )
    """包含的文本块数量 — 从 ES 索引进度反推
       【用途】前端显示"本文共 N 个知识点"、覆盖面统计中的 chunk 计数"""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )
    """文档入库时间 — 数据库端自动填充 (CURRENT_TIMESTAMP)
       【原理】server_default=func.now() 确保即使用原始 SQL INSERT 也会有时戳"""
