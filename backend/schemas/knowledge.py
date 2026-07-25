# ============================================================================
# 模块: schemas/knowledge.py — 知识库相关的 Pydantic 模型
# ============================================================================
# 【功能】定义知识库树形结构、文档列表、搜索结果、更新请求的 Schema。
#
# 【知识库树形结构】是一棵多级分类树，如:
#   白酒 > 香型 > 酱香
#   葡萄酒 > 产区 > 波尔多
#   每个节点有 name (英文标识)、label (中文显示)、children (子节点)、count (文章数)
# ============================================================================

from pydantic import BaseModel
from datetime import datetime


class KnowledgeItemResponse(BaseModel):
    """单个知识块 (chunk) 的响应体"""
    id: str
    document_id: str
    chunk_index: int
    chunk_text: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeDocumentResponse(BaseModel):
    """知识文档的响应体 — 用于列表和详情"""
    id: str
    title: str
    author: str | None = None
    source_type: str
    source_url: str | None = None
    alcohol_type: str
    category: str
    status: str
    summary: str | None = None
    doc_metadata: dict | None = None
    chunk_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeTreeResponse(BaseModel):
    """知识分类树节点 — 支持递归嵌套 (children 指向自身类型)"""
    name: str
    """节点英文标识 — 如 'baijiu', 'sauce'"""
    label: str
    """节点中文名 — 如 '白酒', '酱香'"""
    children: list["KnowledgeTreeResponse"] = []
    """子节点列表 — 递归结构，叶子节点的 children 为空列表"""
    count: int = 0
    """该分类及其子分类下的文档总数"""


class KnowledgeListResponse(BaseModel):
    """知识文档分页列表"""
    total: int
    page: int
    page_size: int
    items: list[KnowledgeDocumentResponse]


class KnowledgeSearchResult(BaseModel):
    """知识搜索结果单项"""
    chunk_text: str
    """匹配到的文本块内容"""
    document_title: str
    """所属文档标题"""
    alcohol_type: str
    """酒类类型"""
    category: str
    """知识分类"""
    score: float
    """ES 相关性评分 (BM25 _score)"""


class KnowledgeSearchResponse(BaseModel):
    """知识搜索分页结果"""
    total: int
    page: int
    page_size: int
    items: list[KnowledgeSearchResult]


class KnowledgeUpdateRequest(BaseModel):
    """知识文档更新请求体 — 所有字段可选，只更新传入的字段"""
    title: str | None = None
    alcohol_type: str | None = None
    category: str | None = None
    status: str | None = None
    summary: str | None = None
