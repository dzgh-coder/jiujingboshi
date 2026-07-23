"""Public knowledge routes: GET /knowledge/tree, GET /knowledge/search, GET /faq/hot."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from elasticsearch import AsyncElasticsearch
from sqlalchemy import select, func

from backend.db.session import get_db
from backend.core.dependencies import get_es
from backend.services.knowledge_service import KnowledgeService
from backend.models.query_log import QueryLog

router = APIRouter()


@router.get("/tree")
async def get_knowledge_tree(
    with_counts: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """Get the full knowledge category tree (public-facing)."""
    service = KnowledgeService(db, es)
    tree = await service.get_tree(with_counts=with_counts)
    return {"tree": tree}


@router.get("/search")
async def search_knowledge(
    q: str = Query(..., min_length=1, max_length=500, description="Search query"),
    alcohol_type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """Simple knowledge search via ES."""
    filters = {}
    if alcohol_type:
        filters["alcohol_type"] = alcohol_type
    if category:
        filters["category"] = category

    service = KnowledgeService(db, es)
    result = await service.search(query=q, filters=filters, page=page, page_size=page_size)
    return result


@router.get("/faq/hot")
async def get_hot_faq(
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Get frequently asked questions (based on query logs)."""
    stmt = (
        select(QueryLog.query, func.count(QueryLog.id).label("cnt"))
        .group_by(QueryLog.query)
        .order_by(func.count(QueryLog.id).desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    rows = result.all()

    items = [{"query": row[0], "count": row[1]} for row in rows]
    return {"items": items}
