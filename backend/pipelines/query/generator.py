# ============================================================================
# 模块: query/generator.py — LLM 流式生成器
# ============================================================================
# 【功能】将检索到的参考文档和用户问题交给 DeepSeek Chat 生成自然语言回答。
#         以流式 (streaming) 逐 token 产出，实现打字机效果。
#
# 【原理】
# 1. System Prompt (系统提示):
#    - 角色设计: "你是酒经博士，一位精通全球酒类知识的专家"
#    - 行为约束: "基于提供的参考文档，不编造信息" (防幻觉)
#    - 格式要求: "回答结尾附上参考来源"
#    系统提示是 Prompt Engineering 的核心 — 定义 AI 的人设和行为规则。
#
# 2. Streaming (流式生成):
#    LLM 不是一次输出整个回答，而是逐 token 预测:
#      token1 → token2|token1 → token3|token1,token2 → ...
#    API 参数 streaming=True → token 生成后立即返回，不等全部完成。
#    前端收到每个 token → 逐个字追加到聊天气泡 → 打字机效果。
#
# 3. 对话历史:
#    最近 10 条消息 (5 轮对话) 加入 prompt，让 LLM 理解上下文。
#    ConversationBufferWindowMemory 模式: 固定窗口，防止上下文过长。
#
# 4. astream() vs ainvoke():
#    - astream(): 异步生成器，yield 每个 token
#    - ainvoke(): 一次性返回完整回答
#    astream() 配合 SSE 实现流式推送。
#
# 【引用】被 pipelines/query/pipeline.py 的 Step 6 调用
# ============================================================================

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
    """流式回答生成器 — 基于 DeepSeek Chat"""

    def __init__(self):
        self.llm = ChatDeepSeek(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.7,    # 0.7 = 适度的创造性 (避免过于死板或过于随机)
            streaming=True,     # 开启流式输出
        )

    async def generate_stream(
        self, context: str, query: str, history: list[dict] | None = None,
    ) -> AsyncIterator[str]:
        """流式生成 RAG 回答 — 逐 token yield

        【Prompt 结构】(送给 LLM 的完整消息序列)
          [
            SystemMessage("你是酒经博士..."),     ← 系统人设
            历史 User/AI 消息 x N,                 ← 对话上下文 (最多 10 条)
            HumanMessage("参考文档:...\n\n用户问题:...") ← 当前问题 + 检索结果
          ]

        参数:
            context: ContextAssembler 组装的参考文档
            query: 用户问题 (可能是改写后的)
            history: 对话历史

        Yields:
            逐 token 字符串 (如 "茅", "台", "酒", "产", "于", ...)
        """
        if history is None:
            history = []

        # 构建消息列表
        messages: list = [SystemMessage(content=SYSTEM_PROMPT)]

        # 加入最近 10 条历史 (5 轮对话)
        for msg in history[-10:]:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "user":
                messages.append(HumanMessage(content=content))
            else:
                from langchain_core.messages import AIMessage
                messages.append(AIMessage(content=content))

        # 核心: 检索参考文档 + 用户问题
        user_prompt = f"参考文档:\n{context}\n\n用户问题: {query}"
        messages.append(HumanMessage(content=user_prompt))

        # 流式调用 — astream() 返回 AsyncIterator[chunk]
        async for chunk in self.llm.astream(messages):
            token = chunk.content if hasattr(chunk, "content") else str(chunk)
            if token:
                yield token
