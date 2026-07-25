# ============================================================================
# 路由: api/admin/analytics.py — 管理端-数据统计分析
# ============================================================================
# 【功能】提供管理仪表盘的统计数据: 总览、查询热度、知识覆盖面。
#
# 【数据用途】
#   - 总览: 核心指标一览 (用户数/文档数/查询量/FAQ 命中率)
#   - 热度: 了解用户最关心什么 (数据驱动知识库扩充)
#   - 覆盖面: 发现知识短板 (哪些品类/分类的文章太少)
# ============================================================================

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import get_db
from backend.core.security import get_current_admin
from backend.models.user import User
from backend.services.analytics_service import AnalyticsService

router = APIRouter()


@router.get("/overview")
async def get_analytics_overview(
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """获取数据看板总览

    【返回指标】
      - total_users: 注册用户总数
      - total_documents: 知识文档总数 (published)
      - total_contributions: 贡献总数 (所有状态)
      - pending_reviews: 待审核数
      - total_queries: 总查询数
      - faq_hit_rate: FAQ 缓存命中率 (%)
      - today_*: 今日新增
    """
    service = AnalyticsService(db)
    return await service.get_overview()


@router.get("/queries")
async def get_query_heat(
    top_n: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """获取热门查询 Top N (按查询频次降序)

    【原理】从 query_logs 表按 query 字段 GROUP BY + COUNT 排序。
    返回去重后的查询文本和频次。
    """
    service = AnalyticsService(db)
    return await service.get_query_heat(top_n=top_n)


@router.get("/coverage")
async def get_coverage_stats(
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """获取知识覆盖面统计 (按酒类类型和分类的文档分布)

    【用途】发现知识短板:
      - 如果 spirits 类型只有 2 篇文档 ← 需要扩展
      - 如果 beer 的 brewing 分类为 0 ← 需要补充
    """
    service = AnalyticsService(db)
    return await service.get_coverage()
