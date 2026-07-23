from pydantic import BaseModel, Field
from datetime import datetime


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=2000)
    history: list[dict] = Field(default_factory=list)
    filters: dict | None = None
    conversation_id: str | None = None


class ChatSSEEvent(BaseModel):
    event: str
    data: dict


class CitationSource(BaseModel):
    doc_title: str = ""
    section: str = ""
    summary: str = ""


class VisionRequest(BaseModel):
    image_base64: str = Field(..., min_length=1)


class VisionResponse(BaseModel):
    scene_type: str
    entities: list[dict]
    description: str
    knowledge_links: list[dict]
