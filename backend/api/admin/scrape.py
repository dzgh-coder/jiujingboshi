"""Admin scrape routes: POST /scrape (submit task), GET /scrape/tasks."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import get_db
from backend.core.security import get_current_admin
from backend.models.user import User
from backend.services.scrape_service import ScrapeService
from backend.schemas.scrape import ScrapeTaskCreate
from backend.workers.scrape_tasks import scrape_url

router = APIRouter()


@router.post("", status_code=201)
async def create_scrape_task(
    task_data: ScrapeTaskCreate,
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Submit a new web scraping task (admin)."""
    service = ScrapeService(db)
    task = await service.create_task(
        url=task_data.url,
        created_by=current_user.id,
    )

    # Dispatch to Celery worker
    scrape_url.delay(url=task_data.url, created_by=current_user.id)

    return {
        "id": task.id,
        "url": task.url,
        "status": task.status.value,
        "message": "抓取任务已提交",
    }


@router.get("/tasks")
async def list_scrape_tasks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """List scrape tasks with optional status filter (admin)."""
    service = ScrapeService(db)
    result = await service.get_tasks(page=page, page_size=page_size, status_filter=status)
    return result
