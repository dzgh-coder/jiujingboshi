from pydantic import BaseModel
from datetime import datetime


class KnowledgeItemResponse(BaseModel):
    id: str
    document_id: str
    chunk_index: int
    chunk_text: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeDocumentResponse(BaseModel):
    id: str
    title: str
    author: str | None = None
    source_type: str
    source_url: str | None = None
    alcohol_type: str
    category: str
    status: str
    summary: str | None = None
    doc_metadata: dict | None = None
    chunk_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeTreeResponse(BaseModel):
    """Knowledge category tree node."""
    name: str
    label: str
    children: list["KnowledgeTreeResponse"] = []
    count: int = 0


class KnowledgeListResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[KnowledgeDocumentResponse]


class KnowledgeSearchResult(BaseModel):
    chunk_text: str
    document_title: str
    alcohol_type: str
    category: str
    score: float


class KnowledgeSearchResponse(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[KnowledgeSearchResult]


class KnowledgeUpdateRequest(BaseModel):
    title: str | None = None
    alcohol_type: str | None = None
    category: str | None = None
    status: str | None = None
    summary: str | None = None
