# ============================================================================
# 模块: schemas/chat.py — 对话/聊天相关的 Pydantic 模型
# ============================================================================
# 【功能】定义聊天请求、SSE 事件、引文来源、视觉识别请求/响应的数据结构。
#
# 【SSE (Server-Sent Events)】是一种单向流式通信协议：
#   客户端发起 GET/POST → 服务端持续推送文本 → 收到 done 事件后关闭连接。
#   相比 WebSocket 更简单，适合"服务器向客户端推送"的场景。
#   SSE 格式: event: <type>\ndata: <json>\n\n
# ============================================================================

from pydantic import BaseModel, Field
from datetime import datetime


class ChatRequest(BaseModel):
    """RAG 聊天请求体

    【举例】
    {
      "query": "茅台酒是什么香型？",
      "history": [
        {"role": "user", "content": "中国有哪些名酒？"},
        {"role": "assistant", "content": "中国名酒包括茅台、五粮液..."}
      ],
      "filters": {"alcohol_type": "baijiu"},
      "conversation_id": "uuid-of-existing-conversation"
    }
    """
    query: str = Field(..., min_length=1, max_length=2000)
    """用户问题 — 1-2000 字符"""

    history: list[dict] = Field(default_factory=list)
    """对话历史 — [{"role": "user/assistant", "content": "..."}, ...]
       用于多轮对话中的上下文理解和查询改写"""

    filters: dict | None = None
    """可选的检索过滤条件 — 如 {"alcohol_type": "baijiu", "category": "brewing"}"""

    conversation_id: str | None = None
    """已有对话的 ID — 为 None 则创建新对话"""


class ChatSSEEvent(BaseModel):
    """SSE 事件结构 — 用于类型定义和文档生成"""
    event: str     # 事件类型: faq_hit / thinking / token / citation / reminder / done / error
    data: dict     # 事件数据 (JSON 序列化后通过 SSE 推送)


class CitationSource(BaseModel):
    """引文来源信息"""
    doc_title: str = ""
    section: str = ""
    summary: str = ""


class VisionRequest(BaseModel):
    """视觉识别请求体"""
    image_base64: str = Field(..., min_length=1)
    """Base64 编码的图片数据 — 前端在发送前将图片文件编码为 Base64 字符串"""


class VisionResponse(BaseModel):
    """视觉识别响应体"""
    scene_type: str
    """场景类型: label_recognition / brewery_recognition / event_recognition /
       tool_recognition / tasting_recognition / heritage_recognition"""

    entities: list[dict]
    """识别到的实体列表 — 每项 {name, type, knowledge_links}"""

    description: str
    """图片的自然语言描述"""

    knowledge_links: list[dict]
    """关联的知识库条目 — 从 ES 中搜索到的相关 chunk"""
