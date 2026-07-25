# ============================================================================
# 路由: api/admin/scrape.py — 管理端-网页抓取管理
# ============================================================================
# 【功能】管理员提交网页抓取任务，查看任务列表。
#
# 【抓取流程】
#   管理员提交 URL → ScrapeTask (pending) → Celery Worker 异步抓取
#   → 提取文本 → 创建 Contribution → 触发自动审核
#
# 【异步执行】scrape_url.delay() 是 Celery 的异步调用:
#   - .delay() 将任务放入 Redis 消息队列，立即返回
#   - Celery Worker 从队列中取任务并执行
#   - 抓取是耗时的 (网络请求 + HTML 解析)，异步执行不阻塞 API
# ============================================================================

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
    """提交新的网页抓取任务 — 异步执行

    【原理】两步走:
      1. 同步: 创建 ScrapeTask 记录 (status=pending) → 返回给前端
      2. 异步: scrape_url.delay() → Celery Worker 后台执行 (不计入 API 响应时间)
    """
    service = ScrapeService(db)
    task = await service.create_task(
        url=task_data.url,
        created_by=current_user.id,
    )

    # 调度 Celery 异步任务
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
    """查看爬虫任务列表 (支持按状态筛选)"""
    service = ScrapeService(db)
    result = await service.get_tasks(page=page, page_size=page_size, status_filter=status)
    return result
