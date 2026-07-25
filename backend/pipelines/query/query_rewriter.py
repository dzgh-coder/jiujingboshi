# ============================================================================
# 模块: query/query_rewriter.py — 多轮对话查询改写
# ============================================================================
# 【功能】将依赖上下文的指代问题改写为独立完整的查询语句。
#
# 【原理】多轮对话中的"指代消解"(Reference Resolution):
#   - 用户第1轮: "茅台是什么香型？" (完整独立)
#   - 用户第2轮: "那五粮液呢？" (依赖第1轮上下文 — "那" 指代"什么香型")
#   - 改写后: "五粮液是什么香型？" (独立完整，可直接用于检索)
#
# 【为什么需要改写】
#   - 向量检索: "那五粮液呢？" 的语义向量与知识库内容不匹配
#   - BM25 检索: 关键词 "五粮液" 被"那...呢"稀释
#   - LLM 生成: 模型可能不理解"那"指代什么
#   - 改写后所有下游组件都受益
#
# 【实现】用小参数 LLM (temperature=0.0) 做改写:
#   - System Prompt 明确规则 (指代替换 + 独立化)
#   - 取最近 10 条历史 (5 轮对话)
#   - Few-shot 举例引导模型行为
#
# 【引用】被 pipelines/query/pipeline.py 的 Step 2 调用
# ============================================================================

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
    """多轮对话查询改写器 — 消除指代依赖"""

    def __init__(self):
        """初始化 DeepSeek LLM (temperature=0.0 确保确定性输出)"""
        self.llm = ChatDeepSeek(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.0,  # 0.0 = 确定性输出 (改写不需要创造性)
        )

    async def rewrite(self, query: str, history: list[dict]) -> str:
        """将依赖上下文的指代问题改写为独立查询

        【逻辑】
          1. 无历史 → 直接返回原 query (单轮对话不需要改写)
          2. 有历史 → 拼接最近 10 条历史 + 当前 query → LLM 改写
          3. 返回改写后的独立查询

        参数:
            query: 用户当前问题 (可能含指代词)
            history: [{"role": "user/assistant", "content": "..."}, ...]

        返回:
            改写后的独立查询字符串
        """
        if not history:
            return query

        # 构建历史文本 — 取最近 10 条 (5 轮对话)
        history_text = "\n".join(
            f"{'用户' if m['role'] == 'user' else '助手'}: {m['content']}"
            for m in history[-10:]
        )

        messages = [
            SystemMessage(content=REWRITE_SYSTEM_PROMPT),
            HumanMessage(content=f"历史:\n{history_text}\n\n当前: {query}"),
        ]
        response = await self.llm.ainvoke(messages)
        return response.content.strip()
