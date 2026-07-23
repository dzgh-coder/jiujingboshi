from langchain_deepseek import ChatDeepSeek
from langchain_core.messages import HumanMessage, SystemMessage

from backend.core.config import get_settings

settings = get_settings()

REWRITE_SYSTEM_PROMPT = """你是一个查询改写助手。根据对话历史和用户当前问题，生成一个独立、完整的查询语句。

规则：
1. 将指代词（"它"、"这个"、"那"、"他"等）替换为明确的主语
2. 如果当前问题已经完整独立，直接返回原问题
3. 只返回改写后的问题，不要加任何解释

示例：
历史: 用户问"茅台是哪年创立的？" 助手回答"茅台创立于..."
当前: "那它的酿造工艺呢？"
输出: 茅台的酿造工艺是什么？"""


class QueryRewriter:
    """多轮对话查询改写器"""

    def __init__(self):
        self.llm = ChatDeepSeek(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.0,
        )

    async def rewrite(self, query: str, history: list[dict]) -> str:
        """将依赖上下文的指代问题改写为独立查询"""
        if not history:
            return query

        # 构建历史文本
        history_text = "\n".join(
            f"{'用户' if m['role'] == 'user' else '助手'}: {m['content']}"
            for m in history[-10:]  # 取最近 10 条
        )

        messages = [
            SystemMessage(content=REWRITE_SYSTEM_PROMPT),
            HumanMessage(content=f"历史:\n{history_text}\n\n当前: {query}"),
        ]
        response = await self.llm.ainvoke(messages)
        return response.content.strip()
