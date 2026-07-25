# ============================================================================
# 路由: api/public/chat.py — RAG 对话接口 (SSE 流式)
# ============================================================================
# 【功能】核心业务接口 — 接收用户问题，执行完整 RAG 查询流水线，
#         以 SSE (Server-Sent Events) 流式返回 AI 生成的回答。
#
# 【SSE 协议】
#   Server-Sent Events 是一种单向流式通信:
#   服务端持续推送 event:data 对，客户端通过 EventSource API 逐条读取。
#   格式: event: <type>\ndata: <json>\n\n
#   与 WebSocket 对比: SSE 更简单 (纯 HTTP)、自动重连、只在服务器→客户端单向通信。
#
# 【SSE 事件类型】
#   faq_hit:    FAQ 缓存命中 {hit: bool, answer?: str, ...}
#   thinking:   处理进度 {step: "embedding"|"rewriting"|"retrieving"|"reranking"}
#   token:      逐字 LLM token {content: str}
#   citation:   引文来源 {sources: [...]}
#   reminder:   健康饮酒提醒 {message: str}
#   done:       完成 {conversation_id: str, tokens_used: int}
#   error:      错误 {message: str}
#
# 【引用】被 api/router.py 挂载到 /api/chat
#         测试文件: tests/integration/test_api_chat.py
# ============================================================================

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
    """SSE 流式 RAG 对话端点

    【原理】这是一个 POST 端点但返回 StreamingResponse (非普通 JSON):
      1. 创建/确认对话 (Conversation)
      2. 保存用户消息 (Message)
      3. 执行 RAG 查询流水线 (async generator 逐 token 产出)
      4. 每个 token 包装为 SSE 格式推送给前端
      5. 流结束后保存 AI 回答 + 查询日志

    【为什么用 POST 而非 GET】
      GET 请求体不便携带大量数据；POST 可以携带 JSON body (history, filters)。
      虽然 SSE 标准常用 GET，但 POST + StreamingResponse 同样可行。

    【FastAPI 依赖注入链】
      Depends(get_current_user) → 先验证 JWT (401 拦截)
      Depends(get_db) → 提供数据库会话
      Depends(get_es) → 提供 ES 客户端
      Depends(get_redis) → 提供 Redis 客户端
      这四个依赖并行注入 (因为它们之间没有依赖关系)
    """

    async def event_generator():
        """内部异步生成器 — 逐 event 产出 SSE 事件

        【原理】async generator (yield) 实现流式输出:
          每次 yield 一个事件 dict → sse_wrapper 转为 SSE 格式 → 立即发送给客户端
          → 客户端收到 incrementally，不需要等全部生成完
        """
        conversation_id = request.conversation_id

        # Step 1: 创建/确认对话
        if not conversation_id:
            conv = Conversation(
                id=str(uuid.uuid4()),
                user_id=current_user.id,
                title=request.query[:100],  # 截取前 100 字作标题
            )
            db.add(conv)
            await db.flush()  # 获得 conv.id
            conversation_id = conv.id

        # Step 2: 保存用户消息
        user_msg = Message(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role="user",
            content=request.query,
        )
        db.add(user_msg)
        await db.flush()

        # Step 3: 追踪变量 (用于分析统计)
        faq_was_hit = False
        full_response = ""
        tokens_used = 0

        try:
            # ---- 核心: 执行 RAG 查询流水线 ----
            async for event in run_query_pipeline(
                query=request.query,
                history=request.history,
                filters=request.filters,
                user_id=current_user.id,
                conversation_id=conversation_id,
            ):
                event_type = event["event"]
                event_data = event["data"]

                # 追踪 FAQ 命中和 token 计数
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

        # Step 4: 保存 AI 回答
        if full_response:
            assistant_msg = Message(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role="assistant",
                content=full_response,
            )
            db.add(assistant_msg)

        # Step 5: 记录查询日志 (统计分析用)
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
        """将事件生成器包装为标准 SSE 格式

        【原理】SSE 协议格式 (RFC 标准的子集):
          event: <事件类型>\n
          data: <JSON字符串>\n
          \n         ← 空行表示一条消息结束

        每个 yield 发送一个完整的事件块给客户端。
        """
        async for event in event_generator():
            event_type = event["event"]
            data_str = event["data"] if isinstance(event["data"], str) else json.dumps(event["data"], ensure_ascii=False)
            yield f"event: {event_type}\ndata: {data_str}\n\n"

    return StreamingResponse(
        sse_wrapper(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",     # 禁用浏览器缓存
            "Connection": "keep-alive",       # 保持长连接
            "X-Accel-Buffering": "no",        # 禁用 Nginx 缓冲 (SSE 需要实时推送)
        },
    )


@router.post("/vision")
async def chat_vision(
    request: VisionRequest,
    current_user: User = Depends(get_current_user),
):
    """多模态视觉识别接口 — 上传图片，识别酒类相关场景

    【原理】Vision Pipeline 的流程:
      1. SceneClassifier: 判断图片场景 (酒标/酒厂/活动/工具/品鉴/文物)
      2. Qwen-VL-Max: 按场景类型提取结构化信息
      3. KnowledgeAssociator: 在 ES 中搜索识别到的实体的相关知识

    【输入】Base64 编码的图片 (JPEG 优先)
    【输出】{scene_type, entities, description, knowledge_links}
    """
    try:
        result = await run_vision_pipeline(
            image_base64=request.image_base64,
            user_id=current_user.id,
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"图像识别失败: {str(exc)}")
