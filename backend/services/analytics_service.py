# ============================================================================
# 服务: analytics_service.py — 数据统计分析服务
# ============================================================================
# 【功能】提供管理仪表盘的三个维度的统计数据:
#   1. 总览 (Overview): 核心指标一览 (用户/文档/查询/FAQ命中率)
#   2. 查询热度 (Query Heat): 用户最常搜索的 Top N 问题
#   3. 知识覆盖面 (Coverage): 各酒类/分类的文档分布 (发现知识短板)
#
# 【原理】统计计算全部在后端完成 (聚合查询)，前端只负责渲染图表。
#         这样设计的好处:
#   1. 数据库离数据近 — 聚合查询在 PG 中执行 (利用索引和查询优化器)
#   2. 减少数据传输 — 后端返回聚合后的几十条结果，而非原始几千行数据
#   3. 缓存友好 — 统计结果可缓存 (如 Redis TTL 5 分钟)
#
# 【聚合查询模式】
#   所有统计方法使用相同的模式:
#     1. func.count() — 计数 (COUNT 聚合)
#     2. .group_by() — 分组 (按分类/酒类等维度)
#     3. func.sum() — 求和 (chunk 总数)
#     4. today_start 过滤 — 今日数据 (UTC 零点截断)
#
# 【FAQ 命中率计算】
#   faq_hit_rate = (faq_hit == True 的条数 / 总查询数) × 100
#   这是衡量缓存策略有效性的核心 KPI:
#     - 命中率高 (>50%): 缓存有效，节省大量 LLM 成本和延迟
#     - 命中率低 (<10%): 用户问题太分散，缓存策略需要优化
#
# 【引用】
#   - 被 api/admin/analytics.py 调用 (三个 GET 端点)
#   - 使用 models/ 下的 User, KnowledgeDocument, Contribution, QueryLog
# ============================================================================

from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text

from backend.models.user import User
from backend.models.knowledge_document import KnowledgeDocument, DocumentStatus
from backend.models.contribution import Contribution, ContributionStatus
from backend.models.query_log import QueryLog


class AnalyticsService:
    """统计分析服务 — 管理仪表盘的数据聚合

    【设计思路】统计逻辑在服务层封装，API 路由层只负责 HTTP 层面的关注。
              这样可以: 缓存统计结果、单元测试统计逻辑、独立优化查询性能。
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_overview(self) -> dict:
        """获取数据看板总览 — 8 个核心指标的当前状态

        【原理】对所有关键表执行 COUNT 聚合查询。
        每个查询独立执行 (可以并发优化，但当前 N=8 的串行开销可接受)。

        【返回指标】
          - total_users: 注册用户总数
          - total_documents: 已发布知识文档数 (status=published)
          - total_contributions: 所有贡献总数 (所有状态)
          - pending_reviews: 待审核贡献数 (管理员需要处理的)
          - total_queries: 累计查询数 (历史所有)
          - faq_hit_rate: FAQ 缓存命中率 (%) — KPI 指标
          - today_queries: 今日查询数 (UTC 时间)
          - today_contributions: 今日贡献数
        """
        # 用户总数
        user_count = (await self.db.execute(
            select(func.count(User.id))
        )).scalar() or 0

        # 已发布文档总数 (仅统计 published，排除 removed)
        doc_count = (await self.db.execute(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.status == DocumentStatus.published
            )
        )).scalar() or 0

        # 所有贡献总数 (所有状态: pending + approved + rejected)
        contrib_count = (await self.db.execute(
            select(func.count(Contribution.id))
        )).scalar() or 0

        # 待审核数 (管理员需要人工处理的)
        pending_count = (await self.db.execute(
            select(func.count(Contribution.id)).where(
                Contribution.status == ContributionStatus.pending
            )
        )).scalar() or 0

        # 累计查询总数
        query_count = (await self.db.execute(
            select(func.count(QueryLog.id))
        )).scalar() or 0

        # FAQ 缓存命中率 — 核心性能指标
        # 【原理】分别统计总查询数和命中数，计算比率。
        # 注意: 使用 is_(True) 而非 == True (SQLAlchemy 布尔字段的正确写法)
        faq_hit_count = (await self.db.execute(
            select(func.count(QueryLog.id)).where(QueryLog.faq_hit.is_(True))
        )).scalar() or 0
        faq_hit_rate = (faq_hit_count / query_count * 100) if query_count > 0 else 0.0

        # 今日数据 — UTC 零点作为截断时间
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today_queries = (await self.db.execute(
            select(func.count(QueryLog.id)).where(QueryLog.created_at >= today_start)
        )).scalar() or 0

        today_contributions = (await self.db.execute(
            select(func.count(Contribution.id)).where(Contribution.created_at >= today_start)
        )).scalar() or 0

        return {
            "total_users": user_count,
            "total_documents": doc_count,
            "total_contributions": contrib_count,
            "pending_reviews": pending_count,
            "total_queries": query_count,
            "faq_hit_rate": round(faq_hit_rate, 1),  # 保留一位小数 (如 42.3%)
            "today_queries": today_queries,
            "today_contributions": today_contributions,
        }

    async def get_query_heat(self, top_n: int = 50) -> dict:
        """获取热门查询 Top N — 按查询频次降序排列

        【原理】SQL:
          SELECT query, COUNT(*) as cnt, MAX(created_at) as last_q
          FROM query_logs
          GROUP BY query
          ORDER BY cnt DESC
          LIMIT top_n

        【用途】
          - 了解用户最关心什么 (数据驱动知识库扩展方向)
          - 如果某问题被频繁查询但 FAQ 命中率低 → 应添加预置答案
          - 发现热点趋势 (如某款新酒发布后查询暴增)

        【参数】
          top_n: 返回前 N 条热门查询 (默认 50)

        【返回】
          {items: [{query, count, last_queried}, ...], total_unique_queries: N}
        """
        stmt = (
            select(
                QueryLog.query,
                func.count(QueryLog.id).label("cnt"),
                func.max(QueryLog.created_at).label("last_q"),  # 最后查询时间
            )
            .group_by(QueryLog.query)
            .order_by(text("cnt DESC"))  # 按频次降序
            .limit(top_n)
        )
        result = await self.db.execute(stmt)
        rows = result.all()

        items = [
            {"query": row[0], "count": row[1], "last_queried": row[2]}
            for row in rows
        ]

        # 去重查询总数 — 反映查询的多样性
        total_unique = (await self.db.execute(
            select(func.count(func.distinct(QueryLog.query)))
        )).scalar() or 0

        return {
            "items": items,
            "total_unique_queries": total_unique,
        }

    async def get_coverage(self) -> dict:
        """获取知识覆盖面统计 — 按酒类类型和知识分类的文档分布

        【原理】两个 GROUP BY 查询:
          1. GROUP BY alcohol_type → 各酒类的文档数和 chunk 数
          2. GROUP BY category → 各分类的文档数和 chunk 数
          百分比基于已发布文档总数计算。

        【用途】发现知识短板:
          - 如果 spirits 类型只有 2 篇文档 → 需要扩充烈酒知识
          - 如果 beer 的 brewing 分类为 0 → 需要补充啤酒酿造知识
          - 数据驱动的内容规划

        【返回】
          {total_documents, total_chunks,
           by_alcohol_type: [{category, doc_count, chunk_count, percentage}, ...],
           by_category: [{category, doc_count, chunk_count, percentage}, ...]}
        """
        # 按酒类类型分组统计
        type_stmt = (
            select(
                KnowledgeDocument.alcohol_type,
                func.count(KnowledgeDocument.id).label("doc_cnt"),
                func.sum(KnowledgeDocument.chunk_count).label("chunk_cnt"),  # SUM 聚合
            )
            .where(KnowledgeDocument.status == DocumentStatus.published)
            .group_by(KnowledgeDocument.alcohol_type)
        )
        type_result = await self.db.execute(type_stmt)
        type_rows = type_result.all()

        # 按知识分类分组统计
        cat_stmt = (
            select(
                KnowledgeDocument.category,
                func.count(KnowledgeDocument.id).label("doc_cnt"),
                func.sum(KnowledgeDocument.chunk_count).label("chunk_cnt"),
            )
            .where(KnowledgeDocument.status == DocumentStatus.published)
            .group_by(KnowledgeDocument.category)
        )
        cat_result = await self.db.execute(cat_stmt)
        cat_rows = cat_result.all()

        # 计算总数 (用于百分比)
        total_docs = sum(r[1] for r in type_rows)
        total_chunks = sum(r[2] or 0 for r in type_rows)

        # 构建按酒类的覆盖面数据
        by_alcohol_type = [
            {
                "category": r[0],
                "doc_count": r[1],
                "chunk_count": r[2] or 0,
                "percentage": round(r[1] / total_docs * 100, 1) if total_docs > 0 else 0.0,
            }
            for r in type_rows
        ]

        # 构建按分类的覆盖面数据
        by_category = [
            {
                "category": r[0],
                "doc_count": r[1],
                "chunk_count": r[2] or 0,
                "percentage": round(r[1] / total_docs * 100, 1) if total_docs > 0 else 0.0,
            }
            for r in cat_rows
        ]

        return {
            "total_documents": total_docs,
            "total_chunks": total_chunks,
            "by_alcohol_type": by_alcohol_type,
            "by_category": by_category,
        }
