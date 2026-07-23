import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from backend.models.contribution import Contribution, ContributionStatus, ContributionSourceType


class ContributionService:
    """User knowledge contribution service."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def submit_text(
        self,
        user_id: str,
        title: str,
        content: str,
        category: str,
        references: str | None = None,
    ) -> Contribution:
        """Submit a text-based knowledge contribution."""
        contribution = Contribution(
            id=str(uuid.uuid4()),
            contributor_id=user_id,
            title=title,
            content=content,
            category=category,
            references=references,
            source_type=ContributionSourceType.user_submit_text,
            status=ContributionStatus.pending,
        )
        self.db.add(contribution)
        await self.db.flush()
        return contribution

    async def submit_document(
        self,
        user_id: str,
        title: str,
        content: str,
        category: str,
        filename: str,
    ) -> Contribution:
        """Submit a document-based knowledge contribution (content already extracted)."""
        contribution = Contribution(
            id=str(uuid.uuid4()),
            contributor_id=user_id,
            title=title,
            content=content,
            category=category,
            source_type=ContributionSourceType.user_submit_doc,
            status=ContributionStatus.pending,
        )
        self.db.add(contribution)
        await self.db.flush()
        return contribution

    async def submit_scraped(
        self,
        user_id: str,
        title: str,
        content: str,
        category: str,
        source_url: str,
    ) -> Contribution:
        """Submit a scraped knowledge contribution."""
        contribution = Contribution(
            id=str(uuid.uuid4()),
            contributor_id=user_id,
            title=title,
            content=content,
            category=category,
            source_type=ContributionSourceType.scraped,
            source_url=source_url,
            status=ContributionStatus.pending,
        )
        self.db.add(contribution)
        await self.db.flush()
        return contribution

    async def get_my_contributions(
        self,
        user_id: str,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
    ) -> dict:
        """Get a user's contributions with optional status filter."""
        stmt = select(Contribution).where(Contribution.contributor_id == user_id)

        if status_filter:
            stmt = stmt.where(Contribution.status == status_filter)

        # Count
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # Paginate
        offset = (page - 1) * page_size
        stmt = stmt.order_by(Contribution.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        contributions = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(contributions),
        }

    async def get_contribution_by_id(self, contribution_id: str) -> Contribution | None:
        """Get a single contribution by ID."""
        result = await self.db.execute(
            select(Contribution).where(Contribution.id == contribution_id)
        )
        return result.scalar_one_or_none()
