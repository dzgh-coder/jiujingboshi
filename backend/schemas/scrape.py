from pydantic import BaseModel, Field
from datetime import datetime


class ScrapeTaskCreate(BaseModel):
    url: str = Field(..., max_length=2048)


class ScrapeTaskResponse(BaseModel):
    id: str
    url: str
    status: str
    result_summary: str | None = None
    created_by: str
    created_at: datetime
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}


class ScrapeTaskListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[ScrapeTaskResponse]
