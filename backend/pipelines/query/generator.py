"""Generator: DeepSeek Chat streaming generation with RAG system prompt.

Yields tokens one-by-one via async iterator for SSE delivery.
"""

from collections.abc import AsyncIterator

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_deepseek import ChatDeepSeek

from backend.core.config import get_settings

settings = get_settings()

SYSTEM_PROMPT = """你是酒经博士，一位精通全球酒类知识的专家。你的回答应当：
1. 基于提供的参考文档，不编造信息
2. 使用自然亲切的中文，适当引用专业术语
3. 回答结尾附上参考来源"""


class Generator:
    """Streaming answer generator powered by DeepSeek Chat."""

    def __init__(self):
        self.llm = ChatDeepSeek(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.7,
            streaming=True,
        )

    async def generate_stream(
        self,
        context: str,
        query: str,
        history: list[dict] | None = None,
    ) -> AsyncIterator[str]:
        """Stream generated tokens for the RAG answer.

        Args:
            context: Assembled reference context from retrieved chunks.
            query: The user's (possibly rewritten) query.
            history: Optional conversation history.

        Yields:
            Token strings, one at a time.
        """
        if history is None:
            history = []

        # Build messages
        messages: list = [SystemMessage(content=SYSTEM_PROMPT)]

        # Include recent history (last 5 turns) for conversational continuity
        for msg in history[-10:]:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "user":
                messages.append(HumanMessage(content=content))
            else:
                from langchain_core.messages import AIMessage
                messages.append(AIMessage(content=content))

        # Final user prompt with context
        user_prompt = f"参考文档:\n{context}\n\n用户问题: {query}"
        messages.append(HumanMessage(content=user_prompt))

        async for chunk in self.llm.astream(messages):
            token = chunk.content if hasattr(chunk, "content") else str(chunk)
            if token:
                yield token
