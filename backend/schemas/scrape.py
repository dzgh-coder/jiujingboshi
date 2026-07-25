# ============================================================================
# 模块: schemas/scrape.py — 爬虫任务相关的 Pydantic 模型
# ============================================================================
# 【功能】定义爬虫任务创建请求和分页响应的 Schema。
# ============================================================================

from pydantic import BaseModel, Field
from datetime import datetime


class ScrapeTaskCreate(BaseModel):
    """爬虫任务创建请求"""
    url: str = Field(..., max_length=2048)


class ScrapeTaskResponse(BaseModel):
    """单个爬虫任务的响应体"""
    id: str
    url: str
    status: str
    """pending / running / completed / failed"""
    result_summary: str | None = None
    created_by: str
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class ScrapeTaskListResponse(BaseModel):
    """爬虫任务分页列表"""
    total: int
    page: int
    page_size: int
    items: list[ScrapeTaskResponse]
