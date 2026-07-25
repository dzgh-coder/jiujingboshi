# ============================================================================
# 路由: api/admin/audit.py — 管理端-审核流程
# ============================================================================
# 【功能】管理员查看待审核队列，执行审核操作 (通过/驳回/修改后通过)。
#
# 【审核操作】
#   approve:    直接通过 — 贡献质量合格，直接入库
#   reject:     驳回 — 贡献不符合标准，附驳回原因 (用户可见)
#   edit+approve: 修改后通过 — 管理员编辑了内容再通过
#
# 【审核日志】每次操作自动记录到 audit_logs 表，用于追溯。
#
# 【引用】被 api/router.py 挂载到 /api/admin/audit
# ============================================================================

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
    """获取审核队列 (默认只显示 pending 状态的贡献)

    【排序】按创建时间升序 (先提交的先审)
    """
    service = AuditService(db)
    result = await service.get_queue(page=page, page_size=page_size, status_filter=status)
    return result


@router.post("/{contribution_id}/approve")
async def approve_contribution(
    contribution_id: str,
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
):
    """审核通过 — 将贡献状态改为 approved

    【后续流程】(由 audit_tasks.py 或 service 触发)
      1. approved → 创建 KnowledgeDocument
      2. → 调用 ingest pipeline 入库 ES
      3. → contribution.knowledge_document_id 更新为入库后的文档 ID
    """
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
    """驳回贡献 — 必须提供驳回原因 (action.reason)

    【用户体验】驳回原因会被用户看到，应该具体描述问题:
      如 "内容过于简短，缺乏实质性信息" 而非 "不合格"
    """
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
    """修改后通过 — 管理员编辑内容后再审核通过

    【使用场景】
      - 贡献内容有价值但格式/表述需要润色
      - 管理员修正事实错误后入库
      - 合并多个相似贡献
    """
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
