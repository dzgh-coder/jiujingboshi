from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text

from backend.models.user import User
from backend.models.knowledge_document import KnowledgeDocument, DocumentStatus
from backend.models.contribution import Contribution, ContributionStatus
from backend.models.query_log import QueryLog


class AnalyticsService:
    """Analytics dashboard service."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_overview(self) -> dict:
        """Get analytics overview: counts and rates."""
        # Total users
        user_count = (await self.db.execute(
            select(func.count(User.id))
        )).scalar() or 0

        # Total documents (published)
        doc_count = (await self.db.execute(
            select(func.count(KnowledgeDocument.id)).where(
                KnowledgeDocument.status == DocumentStatus.published
            )
        )).scalar() or 0

        # Total contributions
        contrib_count = (await self.db.execute(
            select(func.count(Contribution.id))
        )).scalar() or 0

        # Pending reviews
        pending_count = (await self.db.execute(
            select(func.count(Contribution.id)).where(
                Contribution.status == ContributionStatus.pending
            )
        )).scalar() or 0

        # Total queries
        query_count = (await self.db.execute(
            select(func.count(QueryLog.id))
        )).scalar() or 0

        # FAQ hit rate
        faq_hit_count = (await self.db.execute(
            select(func.count(QueryLog.id)).where(QueryLog.faq_hit.is_(True))
        )).scalar() or 0
        faq_hit_rate = (faq_hit_count / query_count * 100) if query_count > 0 else 0.0

        # Today queries
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        today_queries = (await self.db.execute(
            select(func.count(QueryLog.id)).where(QueryLog.created_at >= today_start)
        )).scalar() or 0

        # Today contributions
        today_contributions = (await self.db.execute(
            select(func.count(Contribution.id)).where(Contribution.created_at >= today_start)
        )).scalar() or 0

        return {
            "total_users": user_count,
            "total_documents": doc_count,
            "total_contributions": contrib_count,
            "pending_reviews": pending_count,
            "total_queries": query_count,
            "faq_hit_rate": round(faq_hit_rate, 1),
            "today_queries": today_queries,
            "today_contributions": today_contributions,
        }

    async def get_query_heat(self, top_n: int = 50) -> dict:
        """Get hot query list ordered by frequency."""
        stmt = (
            select(QueryLog.query, func.count(QueryLog.id).label("cnt"), func.max(QueryLog.created_at).label("last_q"))
            .group_by(QueryLog.query)
            .order_by(text("cnt DESC"))
            .limit(top_n)
        )
        result = await self.db.execute(stmt)
        rows = result.all()

        items = [
            {"query": row[0], "count": row[1], "last_queried": row[2]}
            for row in rows
        ]

        total_unique = (await self.db.execute(
            select(func.count(func.distinct(QueryLog.query)))
        )).scalar() or 0

        return {
            "items": items,
            "total_unique_queries": total_unique,
        }

    async def get_coverage(self) -> dict:
        """Get knowledge coverage stats by alcohol_type and category."""
        # By alcohol_type
        type_stmt = (
            select(
                KnowledgeDocument.alcohol_type,
                func.count(KnowledgeDocument.id).label("doc_cnt"),
                func.sum(KnowledgeDocument.chunk_count).label("chunk_cnt"),
            )
            .where(KnowledgeDocument.status == DocumentStatus.published)
            .group_by(KnowledgeDocument.alcohol_type)
        )
        type_result = await self.db.execute(type_stmt)
        type_rows = type_result.all()

        # By category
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

        total_docs = sum(r[1] for r in type_rows)
        total_chunks = sum(r[2] or 0 for r in type_rows)

        by_alcohol_type = [
            {
                "category": r[0],
                "doc_count": r[1],
                "chunk_count": r[2] or 0,
                "percentage": round(r[1] / total_docs * 100, 1) if total_docs > 0 else 0.0,
            }
            for r in type_rows
        ]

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
