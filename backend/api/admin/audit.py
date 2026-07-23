"""Admin audit routes: GET queue, POST approve/reject, PUT edit."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from backend.db.session import get_db
from backend.core.security import get_current_admin
from backend.models.user import User
from backend.services.audit_service import AuditService
from backend.schemas.audit import AuditAction

router = APIRouter()


@router.get("/queue")
async def get_audit_queue(
    status: str | None = Query(default="pending"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Get the audit queue (contributions pending review)."""
    service = AuditService(db)
    result = await service.get_queue(page=page, page_size=page_size, status_filter=status)
    return result


@router.post("/{contribution_id}/approve")
async def approve_contribution(
    contribution_id: str,
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Approve a knowledge contribution."""
    service = AuditService(db)
    updated = await service.approve(contribution_id, reviewer_id=current_user.id)
    if updated is None:
        raise HTTPException(status_code=404, detail="贡献记录不存在")
    return {
        "success": True,
        "contribution_id": contribution_id,
        "status": updated.status.value,
        "message": "审核通过，将触发知识入库",
    }


@router.post("/{contribution_id}/reject")
async def reject_contribution(
    contribution_id: str,
    action: AuditAction,
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Reject a knowledge contribution with a reason."""
    if not action.reason and action.action == "reject":
        raise HTTPException(status_code=400, detail="驳回时必须提供原因")

    service = AuditService(db)
    updated = await service.reject(
        contribution_id,
        reviewer_id=current_user.id,
        reason=action.reason or "未提供原因",
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="贡献记录不存在")
    return {
        "success": True,
        "contribution_id": contribution_id,
        "status": updated.status.value,
        "message": "已驳回",
    }


@router.put("/{contribution_id}/edit")
async def edit_contribution(
    contribution_id: str,
    action: AuditAction,
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """Approve a contribution after editing its content."""
    if not action.edited_content:
        raise HTTPException(status_code=400, detail="修改后通过时必须提供 edited_content")

    service = AuditService(db)
    updated = await service.edit_and_approve(
        contribution_id,
        reviewer_id=current_user.id,
        edited_content=action.edited_content,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="贡献记录不存在")
    return {
        "success": True,
        "contribution_id": contribution_id,
        "status": updated.status.value,
        "message": "已修改并通过审核",
    }
