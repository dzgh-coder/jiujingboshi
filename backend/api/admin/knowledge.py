"""Admin knowledge routes: GET list, PUT update, DELETE remove."""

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
    current_user: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
):
    """List knowledge documents (admin)."""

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
    """Update a knowledge document (admin)."""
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
    """Soft-remove a knowledge document (admin)."""
    service = KnowledgeService(db, es)
    removed = await service.remove_item(item_id)
    if not removed:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    return {"success": True, "item_id": item_id}
