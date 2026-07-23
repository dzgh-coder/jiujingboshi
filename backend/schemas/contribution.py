from pydantic import BaseModel, Field
from datetime import datetime


class ContributionCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    content: str = Field(..., min_length=10)
    category: str = Field(..., max_length=200)
    references: str | None = None


class ContributionResponse(BaseModel):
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
    reject_reason: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None

    model_config = {"from_attributes": True}


class ContributionStatus(BaseModel):
    id: str
    title: str
    status: str
    reject_reason: str | None = None
    auto_score: float | None = None
    auto_verdict: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None

    model_config = {"from_attributes": True}
