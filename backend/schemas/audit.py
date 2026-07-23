from pydantic import BaseModel, Field
from datetime import datetime


class AuditAction(BaseModel):
    action: str = Field(..., pattern="^(approve|reject|edit)$")
    reason: str | None = None
    edited_content: str | None = None


class AuditQueueItem(BaseModel):
    id: str
    contributor_id: str
    title: str
    content: str
    category: str
    references: str | None = None
    source_type: str
    source_url: str | None = None
    status: str
    auto_score: float | None = None
    auto_verdict: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditQueueResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AuditQueueItem]


class AuditLogResponse(BaseModel):
    id: str
    contribution_id: str
    action: str
    reviewer_id: str
    reason: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
