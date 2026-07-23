import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from backend.models.scrape_task import ScrapeTask, ScrapeTaskStatus


class ScrapeService:
    """Scrape task management service."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_task(self, url: str, created_by: str) -> ScrapeTask:
        """Create a new scrape task (status: pending)."""
        task = ScrapeTask(
            id=str(uuid.uuid4()),
            url=url,
            status=ScrapeTaskStatus.pending,
            created_by=created_by,
        )
        self.db.add(task)
        await self.db.flush()
        return task

    async def get_tasks(
        self,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
    ) -> dict:
        """Get all scrape tasks with optional status filter."""
        stmt = select(ScrapeTask)

        if status_filter:
            stmt = stmt.where(ScrapeTask.status == status_filter)

        # Count
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # Paginate
        offset = (page - 1) * page_size
        stmt = stmt.order_by(ScrapeTask.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        tasks = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(tasks),
        }

    async def update_status(
        self, task_id: str, status: ScrapeTaskStatus, result_summary: str | None = None
    ) -> ScrapeTask | None:
        """Update scrape task status."""
        result = await self.db.execute(
            select(ScrapeTask).where(ScrapeTask.id == task_id)
        )
        task = result.scalar_one_or_none()
        if not task:
            return None

        task.status = status
        if result_summary is not None:
            task.result_summary = result_summary
        await self.db.flush()
        return task
