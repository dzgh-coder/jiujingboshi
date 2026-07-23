"""Chat routes: POST /chat (SSE streaming), POST /chat/vision."""

import json
import uuid
import asyncio

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from elasticsearch import AsyncElasticsearch
from redis.asyncio import Redis

from backend.db.session import get_db
from backend.core.dependencies import get_es, get_redis
from backend.core.security import get_current_user
from backend.models.user import User
from backend.models.conversation import Conversation
from backend.models.message import Message
from backend.models.query_log import QueryLog
from backend.schemas.chat import ChatRequest, VisionRequest
from backend.pipelines.query.pipeline import run_query_pipeline
from backend.pipelines.vision.pipeline import run_vision_pipeline

router = APIRouter()


@router.post("")
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    es: AsyncElasticsearch = Depends(get_es),
    redis: Redis = Depends(get_redis),
) -> StreamingResponse:
    """SSE streaming RAG chat endpoint.

    SSE Events:
        faq_hit       — {"hit": bool, ...}
        thinking      — {"step": "retrieving"|"generating", "found"?: int}
        token         — {"content": str}
        citation      — {"sources": [...]}
        reminder      — {"message": str}
        done          — {"conversation_id": str, "tokens_used": int}
        error         — {"message": str}
    """

    async def event_generator():
        conversation_id = request.conversation_id

        # Create conversation if needed
        if not conversation_id:
            conv = Conversation(
                id=str(uuid.uuid4()),
                user_id=current_user.id,
                title=request.query[:100],
            )
            db.add(conv)
            await db.flush()
            conversation_id = conv.id

        # Save user message
        user_msg = Message(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role="user",
            content=request.query,
        )
        db.add(user_msg)
        await db.flush()

        # Track for analytics
        faq_was_hit = False
        full_response = ""
        tokens_used = 0

        try:
            async for event in run_query_pipeline(
                query=request.query,
                history=request.history,
                filters=request.filters,
                user_id=current_user.id,
                conversation_id=conversation_id,
            ):
                event_type = event["event"]
                event_data = event["data"]

                if event_type == "faq_hit":
                    if event_data.get("hit"):
                        faq_was_hit = True
                        full_response = event_data.get("answer", "")
                elif event_type == "token":
                    full_response += event_data.get("content", "")
                    tokens_used += 1
                elif event_type == "done":
                    tokens_used = event_data.get("tokens_used", tokens_used)

                yield {
                    "event": event_type,
                    "data": json.dumps(event_data, ensure_ascii=False),
                }
        except Exception as exc:
            yield {
                "event": "error",
                "data": json.dumps({"message": f"内部错误: {str(exc)}"}, ensure_ascii=False),
            }

        # Save assistant message
        if full_response:
            assistant_msg = Message(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role="assistant",
                content=full_response,
            )
            db.add(assistant_msg)

        # log query
        query_log = QueryLog(
            id=str(uuid.uuid4()),
            user_id=current_user.id,
            query=request.query,
            faq_hit=faq_was_hit,
            tokens_used=tokens_used,
        )
        db.add(query_log)
        await db.flush()

    async def sse_wrapper():
        """Wrap the event generator into proper SSE format."""
        async for event in event_generator():
            event_type = event["event"]
            data_str = event["data"] if isinstance(event["data"], str) else json.dumps(event["data"], ensure_ascii=False)
            yield f"event: {event_type}\ndata: {data_str}\n\n"

    return StreamingResponse(
        sse_wrapper(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/vision")
async def chat_vision(
    request: VisionRequest,
    current_user: User = Depends(get_current_user),
):
    """Multi-modal vision recognition for alcohol-related images."""
    try:
        result = await run_vision_pipeline(
            image_base64=request.image_base64,
            user_id=current_user.id,
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"图像识别失败: {str(exc)}")
