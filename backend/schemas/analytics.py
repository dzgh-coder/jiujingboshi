# ============================================================================
# 模块: schemas/analytics.py — 统计分析相关的 Pydantic 模型
# ============================================================================
# 【功能】定义管理后台统计数据看板的 Schema。
#
# 【仪表盘数据纬度】
#   - 总览: 用户数、文档数、查询数、FAQ 命中率
#   - 热度: 高频查询词 Top N
#   - 覆盖面: 各酒类/分类的文档数量和占比
# ============================================================================

from pydantic import BaseModel, Field
from datetime import datetime


class AnalyticsOverview(BaseModel):
    """数据看板总览 — 所有核心统计指标"""
    total_users: int = 0
    total_documents: int = 0
    total_contributions: int = 0
    pending_reviews: int = 0
    """待审核贡献数 — 为 0 时表示审核队列为空"""
    total_queries: int = 0
    faq_hit_rate: float = 0.0
    """FAQ 语义缓存命中率 (%) — 衡量缓存策略有效性"""
    today_queries: int = 0
    today_contributions: int = 0


class QueryHeatItem(BaseModel):
    """高频查询条目"""
    query: str
    """用户原始查询文本"""
    count: int
    """查询次数"""
    last_queried: datetime | None = None
    """最后一次查询时间"""


class CoverageStats(BaseModel):
    """知识覆盖面统计 (单个分类)"""
    category: str
    """分类名: baijiu / wine / 或具体品类"""
    doc_count: int
    """文档数量"""
    chunk_count: int
    """文本块数量"""
    percentage: float = 0.0
    """占比 (%)"""


class CoverageResponse(BaseModel):
    """知识覆盖面统计响应"""
    total_documents: int
    total_chunks: int
    by_alcohol_type: list[CoverageStats]
    """按酒类类型分组"""
    by_category: list[CoverageStats]
    """按知识分类分组"""


class QueryHeatResponse(BaseModel):
    """高频查询响应"""
    items: list[QueryHeatItem]
    total_unique_queries: int
    """去重后的查询总数"""
