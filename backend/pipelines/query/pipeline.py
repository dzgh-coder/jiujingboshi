# ============================================================================
# 模块: pipelines/query/pipeline.py — RAG 查询流水线编排器
# ============================================================================
# 【功能】RAG (Retrieval-Augmented Generation) 的核心编排逻辑。
#         将用户的自然语言问题经过 8 个处理阶段，最终产生流式 AI 答案。
#
# 【RAG 完整流程】
#   用户问题 → [0.Embed] → [1.FAQ缓存检查] → [2.Query改写] →
#   [3.混合检索ES] → [4.ReRank重排] → [5.上下文组装] →
#   [6.LLM流式生成] → [7.后处理(引用/健康提醒/FAQ缓存)]
#
# 【为什么用 Pipeline 架构?】
#   1. 每个阶段独立可测 (单元测试覆盖每个组件)
#   2. 阶段可单独替换 (如切换 ReRanker 模型)
#   3. 性能优化空间 (如 FAQ 缓存命中 → 跳过后 6 个阶段)
#   4. SSE 事件透传 (每个阶段产出 thinking 进度事件，前端实时显示)
#
# 【SSE 事件协议】
#   每个 yield 返回 {"event": str, "data": dict} 格式，
#   由 api/public/chat.py 的 sse_wrapper 转为标准 SSE 格式。
#
# 【引用】
#   - 被 api/public/chat.py 调用 (POST /api/chat 的核心逻辑)
#   - 被 tests/integration/test_query_pipeline.py 集成测试
#   - 被 tests/unit/test_pipeline.py 单元测试
#
# 【技术栈】LangChain (DashScope Embedding + ChatDeepSeek) + ES + Redis + asyncio
# ============================================================================

from collections.abc import AsyncIterator

from langchain_community.embeddings import DashScopeEmbeddings

from backend.core.config import get_settings
from backend.core.dependencies import get_es, get_redis
from backend.pipelines.query.context_assembler import ContextAssembler
from backend.pipelines.query.faq_interceptor import FAQInterceptor
from backend.pipelines.query.generator import Generator
from backend.pipelines.query.hybrid_retriever import HybridRetriever
from backend.pipelines.query.post_processor import PostProcessor
from backend.pipelines.query.query_rewriter import QueryRewriter
from backend.pipelines.query.reranker import RerankerService

settings = get_settings()


async def run_query_pipeline(
    query: str,
    history: list[dict] | None = None,
    filters: dict | None = None,
    user_id: str | None = None,
    conversation_id: str | None = None,
) -> AsyncIterator[dict]:
    """执行完整 RAG 查询流水线，产出 SSE 兼容的事件 dict

    【数据流签名】AsyncIterator[dict] — 异步生成器:
      - async for event in run_query_pipeline(...): 逐步消费事件
      - 每个事件立即通过 SSE 推送到前端 (流式)
      - 不需要等全部生成完再发送

    【SSE 事件类型】
      faq_hit:    FAQ 缓存命中 {hit: bool, answer?, sources?, score?}
      thinking:   进度更新 {step: "embedding"|"faq_check"|"rewriting"|"retrieving"|"reranking"}
      token:      LLM 逐 token 输出 {content: str}
      citation:   引文来源 {sources: [...]}
      reminder:   健康饮酒提醒 {message: str}
      done:       完成标记 {conversation_id: str, tokens_used: int, cached?: bool}
      error:      错误信息 {message: str}

    【参数】
      query:           用户当前问题
      history:         对话历史 (用于查询改写和上下文理解)
      filters:         检索过滤条件 (如按酒类/分类过滤)
      user_id:         用户 ID (用于健康提醒追踪)
      conversation_id: 对话 ID (用于存储关联)
    """
    if history is None:
        history = []

    # ====================================================================
    # Step 0: 将用户问题转为嵌入向量
    # 【原理】文本 → 1024 维向量，后续用于 kNN 向量检索和 FAQ 匹配。
    #         Qwen text-embedding-v3 通过阿里云 DashScope API 调用。
    #         失败则返回 error 并终止流水线。
    # ====================================================================
    yield {"event": "thinking", "data": {"step": "embedding"}}

    try:
        embeddings = DashScopeEmbeddings(
            model=settings.qwen_embedding_model,
            dashscope_api_key=settings.qwen_api_key,
        )
        query_vector = embeddings.embed_query(query)
    except Exception as exc:
        yield {"event": "error", "data": {"message": f"Embedding failed: {exc}"}}
        return

    # ====================================================================
    # Step 1: FAQ 语义缓存检查 — 快速通道 (缓存命中则跳过后续所有阶段)
    # 【原理】在 Redis 中搜索与当前查询语义最接近的历史问题。
    #         如果余弦相似度 ≥ 0.95，直接返回缓存的答案。
    #         这是"80/20 优化"：80% 是常见问题，20% 是冷僻问题。
    #         节省了 ES 检索 + LLM 生成的成本和延迟。
    # ====================================================================
    redis = await get_redis()
    faq = FAQInterceptor(redis)

    yield {"event": "thinking", "data": {"step": "faq_check"}}

    faq_hit = await faq.check(query_vector)
    if faq_hit:
        # 缓存命中 → 直接返回 (emit faq_hit + done，结束流水线)
        yield {
            "event": "faq_hit",
            "data": {
                "hit": True,
                "answer": faq_hit.get("answer", ""),
                "sources": faq_hit.get("sources", []),
                "score": faq_hit.get("score", 0.0),
            },
        }
        yield {
            "event": "done",
            "data": {
                "conversation_id": conversation_id or "",
                "tokens_used": 0,
                "cached": True,       # 标记为缓存命中 (前端可显示 "缓存回答")
            },
        }
        return

    yield {"event": "faq_hit", "data": {"hit": False}}

    # ====================================================================
    # Step 2: 查询改写 (多轮对话场景)
    # 【原理】对话历史中存在指代词时:
    #   上一轮: "茅台是什么香型？"   本轮: "那五粮液呢？"
    #   → 改写为: "五粮液是什么香型？"
    #   用 QueryRewriter (LLM-based) 将依赖上下文的问题转为独立查询。
    #   单轮对话 (无历史) 时跳过此步骤。
    # ====================================================================
    rewritten_query = query
    if history:
        yield {"event": "thinking", "data": {"step": "rewriting"}}
        rewriter = QueryRewriter()
        rewritten_query = await rewriter.rewrite(query, history)

    # ====================================================================
    # Step 3: 混合检索 — ES kNN (向量) + BM25 (关键词) + RRF 融合
    # 【原理】HybridRetriever 同时执行两路检索:
    #   - Dense (kNN): 用查询向量在 ES 中搜索语义相似的 chunk (余弦相似度)
    #   - Sparse (BM25): 用查询文本做关键词匹配 (TF-IDF 变体)
    #   - RRF (Reciprocal Rank Fusion): 融合两路结果 → 统一排名
    #   召回 top_k=10 个 chunk。
    #   如果没有召回结果 → error + 终止。
    # ====================================================================
    yield {"event": "thinking", "data": {"step": "retrieving"}}

    es = await get_es()
    retriever = HybridRetriever(es)
    chunks = await retriever.retrieve(rewritten_query, query_vector, filters=filters, top_k=10)

    yield {"event": "thinking", "data": {"step": "retrieving", "found": len(chunks)}}

    if not chunks:
        yield {"event": "error", "data": {"message": "未找到相关文档，请尝试更换关键词或联系管理员扩展知识库。"}}
        return

    # ====================================================================
    # Step 4: ReRank (精排) — 用交叉编码器对 top_k=10 重排取 top_k=5
    # 【原理】向量检索和 BM25 都是"粗排"，精度有限。
    #         ReRanker (BGE-Reranker-v2-m3) 是一个交叉编码器:
    #         它对 (query, passage) 对进行联合编码 → 输出精确相关性分数。
    #         比向量相似度更准确，但计算量大 → 只在粗排结果上运行 (N=10)。
    #         如果 ReRanker 不可达 → 自动降级用原顺序 + 递减分数 (graceful degradation)。
    # ====================================================================
    yield {"event": "thinking", "data": {"step": "reranking"}}

    reranker = RerankerService()
    passages = [c["chunk_text"] for c in chunks]
    reranked = await reranker.rerank(rewritten_query, passages, top_k=5)
    await reranker.close()

    # 按 reranker 的索引重新排序 chunks
    reranked_chunks = []
    for item in reranked:
        idx = item["index"]
        if idx < len(chunks):
            chunk = dict(chunks[idx])
            chunk["rerank_score"] = item.get("score", 0.0)
            chunk["score"] = item.get("score", 0.0)  # 用 reranker 分数覆盖原分数
            reranked_chunks.append(chunk)

    yield {"event": "thinking", "data": {"step": "reranking", "kept": len(reranked_chunks)}}

    if not reranked_chunks:
        yield {"event": "error", "data": {"message": "未找到相关文档，请尝试更换关键词或联系管理员扩展知识库。"}}
        return

    # ====================================================================
    # Step 5: 上下文组装 — 去重 + 截断 + 标注来源
    # 【原理】ContextAssembler 做三件事:
    #   1. 去重: 同一文档同一章节只保留得分最高的 chunk
    #   2. 截断: 总 token 数不超过 context_max_tokens (4000)
    #            用字符数≈token/2 的近似算法估算
    #   3. 标注: 每个 chunk 添加文档名、章节、酒类等来源标记
    #   结果是送进 LLM 的 "参考文档" (context string)
    # ====================================================================
    assembler = ContextAssembler()
    context = assembler.assemble(reranked_chunks)

    # ====================================================================
    # Step 6: LLM 流式生成 — DeepSeek Chat 逐 token 输出
    # 【原理】Generator 将 context + query + history 拼成 prompt，
    #         调用 DeepSeek Chat API (streaming=True) 逐 token 生成回答。
    #         每个 token 通过 yield 事件立即推送给前端 (流式体验)。
    #         astream() 是 LangChain 的异步流式调用。
    # ====================================================================
    generator = Generator()
    full_response = ""
    token_count = 0

    async for token in generator.generate_stream(context, rewritten_query, history):
        full_response += token
        token_count += 1
        yield {"event": "token", "data": {"content": token}}

    # ====================================================================
    # Step 7: 后处理 — 引用提取 / 健康提醒 / FAQ 缓存
    # 【原理】三个独立的 post-processing 步骤:
    #   7a. 引用提取: 从 LLM 输出的 "[1] 某某来源" 中解析结构化引文
    #   7b. 健康提醒: 检查是否触发饮酒健康提醒 (关键词或连续高度酒查询)
    #   7c. FAQ 缓存: 将此轮 QA 存入 Redis FAQ (异步，不影响返回速度)
    # ====================================================================
    post = PostProcessor(redis)

    # 7a. 提取引用 [N] → 结构化 sources
    clean_response, sources = post.extract_citations(full_response)
    if sources:
        yield {"event": "citation", "data": {"sources": sources}}

    # 7b. 健康饮酒提醒
    reminder = post.check_health_reminder(query, user_id or "")
    if reminder:
        yield {"event": "reminder", "data": {"message": reminder}}

    # 7c. FAQ 缓存 (fire-and-forget — 不等完成)
    import asyncio
    asyncio.create_task(post.cache_to_faq(query_vector, clean_response, sources))

    # ====================================================================
    # Done — 流水线结束
    # ====================================================================
    yield {
        "event": "done",
        "data": {
            "conversation_id": conversation_id or "",
            "tokens_used": token_count,
        },
    }
