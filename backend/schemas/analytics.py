from pydantic import BaseModel, Field
from datetime import datetime


class AnalyticsOverview(BaseModel):
    total_users: int = 0
    total_documents: int = 0
    total_contributions: int = 0
    pending_reviews: int = 0
    total_queries: int = 0
    faq_hit_rate: float = 0.0
    today_queries: int = 0
    today_contributions: int = 0


class QueryHeatItem(BaseModel):
    query: str
    count: int
    last_queried: datetime | None = None


class CoverageStats(BaseModel):
    category: str
    doc_count: int
    chunk_count: int
    percentage: float = 0.0


class CoverageResponse(BaseModel):
    total_documents: int
    total_chunks: int
    by_alcohol_type: list[CoverageStats]
    by_category: list[CoverageStats]


class QueryHeatResponse(BaseModel):
    items: list[QueryHeatItem]
    total_unique_queries: int
