# ============================================================================
# 路由: api/admin/knowledge.py — 管理端-知识库管理
# ============================================================================
# 【功能】管理员对知识文档的 CRUD 操作 (列表/更新/删除)。
#         所有端点需要 Depends(get_current_admin) → 非管理员返回 403。
#
# 【接口】
#   GET    /api/admin/knowledge/list                    — 知识文档列表 (分页+筛选)
#   PUT    /api/admin/knowledge/{item_id}               — 更新文档信息
#   DELETE /api/admin/knowledge/{item_id}               — 软删除文档 (status→removed)
#
# 【软删除 vs 硬删除】
#   软删除: status = "removed"，数据仍保留在数据库中但不再被检索
#   硬删除: DELETE FROM ... WHERE id = ...，数据永久消失
#   这里用软删除是为了: 误删可恢复 + 保留审计轨迹
# ============================================================================

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from elasticsearch import AsyncElasticsearch

from backend.db.session import get_db
from backend.core.dependencies import get_es
from backend.core.security import get_current_admin
from backend.models.user import User
from backend.services.knowledge_service import KnowledgeService
from backend.schemas.knowledge import KnowledgeUpdateRequest

router = APIRouter()


@router.get("/list")
async def list_knowledge(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    alcohol_type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    status: str | None = Query(default=None),
    source_type: str | None = Query(default=None),
    current_user: User = Depends(get_current_admin),   # ← 管理员权限守卫
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """知识文档分页列表 (支持多纬度筛选)

    【筛选纬度】
      - alcohol_type: 酒类 (baijiu / wine / beer / whisky / sake / spirits)
      - category: 分类 (brewing / tasting / history / brand ...)
      - status: 状态 (published / removed)
      - source_type: 来源 (prebuilt / scraped / user_upload)
    """
    filters = {}
    if alcohol_type:
        filters["alcohol_type"] = alcohol_type
    if category:
        filters["category"] = category
    if status:
        filters["status"] = status
    if source_type:
        filters["source_type"] = source_type

    service = KnowledgeService(db, es)
    result = await service.list_items(page=page, page_size=page_size, filters=filters if filters else None)
    return result


@router.put("/{item_id}")
async def update_knowledge(
    item_id: str,
    data: KnowledgeUpdateRequest,
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """更新知识文档 (部分更新)

    【原理】model_dump(exclude_none=True):
      只提交非 None 的字段 → 实现 PATCH 语义 (不覆盖未填写的字段)。
      如只传 {"status": "removed"} 不会把 title 改成 None。
    """
    service = KnowledgeService(db, es)
    updated = await service.update_item(
        item_id, data.model_dump(exclude_none=True)
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    return {"success": True, "item_id": item_id}


@router.delete("/{item_id}")
async def delete_knowledge(
    item_id: str,
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """软删除知识文档 — 将 status 设为 "removed"

    【原理】软删除后:
      - ES 中对应的 chunk 不再被检索 (status=removed 被 filter 排除)
      - PostgreSQL 中记录保留 (可通过 PUT 恢复 status)
    """
    service = KnowledgeService(db, es)
    removed = await service.remove_item(item_id)
    if not removed:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    return {"success": True, "item_id": item_id}
