import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, update as sa_update

from backend.models.contribution import Contribution, ContributionStatus
from backend.models.audit_log import AuditLog


class AuditService:
    """Audit service for reviewing knowledge contributions."""

    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_queue(
        self,
        page: int = 1,
        page_size: int = 20,
        status_filter: str | None = None,
    ) -> dict:
        """Get the audit queue (contributions pending review by default)."""
        if status_filter is None:
            status_filter = ContributionStatus.pending.value

        stmt = select(Contribution).where(Contribution.status == status_filter)

        # Count
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # Paginate
        offset = (page - 1) * page_size
        stmt = stmt.order_by(Contribution.created_at.asc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        contributions = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(contributions),
        }

    async def approve(self, contribution_id: str, reviewer_id: str) -> Contribution | None:
        """Approve a contribution. Status changed to approved."""
        now = datetime.now(timezone.utc)

        stmt = (
            sa_update(Contribution)
            .where(Contribution.id == contribution_id)
            .values(
                status=ContributionStatus.approved,
                reviewer_id=reviewer_id,
                reviewed_at=now,
            )
            .returning(Contribution)
        )
        result = await self.db.execute(stmt)

        # Log the action
        log = AuditLog(
            id=str(uuid.uuid4()),
            contribution_id=contribution_id,
            action="approve",
            reviewer_id=reviewer_id,
            reason=None,
        )
        self.db.add(log)
        await self.db.flush()

        return result.scalar_one_or_none()

    async def reject(
        self, contribution_id: str, reviewer_id: str, reason: str
    ) -> Contribution | None:
        """Reject a contribution with a reason."""
        now = datetime.now(timezone.utc)

        stmt = (
            sa_update(Contribution)
            .where(Contribution.id == contribution_id)
            .values(
                status=ContributionStatus.rejected,
                reviewer_id=reviewer_id,
                reject_reason=reason,
                reviewed_at=now,
            )
            .returning(Contribution)
        )
        result = await self.db.execute(stmt)

        # Log the action
        log = AuditLog(
            id=str(uuid.uuid4()),
            contribution_id=contribution_id,
            action="reject",
            reviewer_id=reviewer_id,
            reason=reason,
        )
        self.db.add(log)
        await self.db.flush()

        return result.scalar_one_or_none()

    async def edit_and_approve(
        self, contribution_id: str, reviewer_id: str, edited_content: str
    ) -> Contribution | None:
        """Approve a contribution after editing its content, then approve."""
        now = datetime.now(timezone.utc)

        stmt = (
            sa_update(Contribution)
            .where(Contribution.id == contribution_id)
            .values(
                content=edited_content,
                status=ContributionStatus.approved,
                reviewer_id=reviewer_id,
                reviewed_at=now,
            )
            .returning(Contribution)
        )
        result = await self.db.execute(stmt)

        # Log the action
        log = AuditLog(
            id=str(uuid.uuid4()),
            contribution_id=contribution_id,
            action="edit",
            reviewer_id=reviewer_id,
            reason="修改后通过",
        )
        self.db.add(log)
        await self.db.flush()

        return result.scalar_one_or_none()

    async def get_logs(
        self,
        contribution_id: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> dict:
        """Get audit log entries, optionally filtered by contribution."""
        stmt = select(AuditLog)
        if contribution_id:
            stmt = stmt.where(AuditLog.contribution_id == contribution_id)

        # Count
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await self.db.execute(count_stmt)
        total = total_result.scalar() or 0

        # Paginate
        offset = (page - 1) * page_size
        stmt = stmt.order_by(AuditLog.created_at.desc()).offset(offset).limit(page_size)
        result = await self.db.execute(stmt)
        logs = result.scalars().all()

        return {
            "total": total,
            "page": page,
            "page_size": page_size,
            "items": list(logs),
        }
