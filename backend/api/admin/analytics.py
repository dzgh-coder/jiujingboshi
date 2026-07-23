"""Admin analytics routes: GET overview, GET queries, GET coverage."""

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
    """Get analytics dashboard overview."""
    service = AnalyticsService(db)
    return await service.get_overview()


@router.get("/queries")
async def get_query_heat(
    top_n: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get the most frequent queries (heat map)."""
    service = AnalyticsService(db)
    return await service.get_query_heat(top_n=top_n)


@router.get("/coverage")
async def get_coverage_stats(
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get knowledge coverage by alcohol type and category."""
    service = AnalyticsService(db)
    return await service.get_coverage()
