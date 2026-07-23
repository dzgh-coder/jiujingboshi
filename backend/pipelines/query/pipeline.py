"""Query Pipeline: orchestrate the full RAG query flow from user input to SSE event stream.

Steps:
  1. Embed query via Qwen (TongyiEmbeddings)
  2. FAQ Interceptor check (semantic cache hit → return cached answer)
  3. Query Rewrite (if conversation history present)
  4. Hybrid Retrieval (ES kNN + BM25 + RRF)
  5. Rerank (BGE-Reranker-v2-m3 cross-encoder)
  6. Context Assembly (dedup + truncate)
  7. Generate stream (DeepSeek Chat SSE)
  8. Post-process (citations, health reminder, FAQ cache)
"""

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
    """Execute the full RAG query pipeline, yielding SSE-compatible event dicts.

    Each yielded dict has: {"event": str, "data": dict}

    Events:
        faq_hit    — FAQ cache hit (skip remaining pipeline)
        thinking   — progress update (which step, intermediate counts)
        token      — LLM-generated text token
        citation   — extracted source references
        reminder   — health drinking reminder (if triggered)
        done       — completion marker with conversation_id + tokens_used
        error      — error event with message
    """
    if history is None:
        history = []

    # ------------------------------------------------------------------
    # Step 0: Embed query
    # ------------------------------------------------------------------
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

    # ------------------------------------------------------------------
    # Step 1: FAQ Interceptor
    # ------------------------------------------------------------------
    redis = await get_redis()
    faq = FAQInterceptor(redis)

    yield {"event": "thinking", "data": {"step": "faq_check"}}

    faq_hit = await faq.check(query_vector)
    if faq_hit:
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
                "cached": True,
            },
        }
        return

    yield {"event": "faq_hit", "data": {"hit": False}}

    # ------------------------------------------------------------------
    # Step 2: Query Rewrite
    # ------------------------------------------------------------------
    rewritten_query = query
    if history:
        yield {"event": "thinking", "data": {"step": "rewriting"}}
        rewriter = QueryRewriter()
        rewritten_query = await rewriter.rewrite(query, history)

    # ------------------------------------------------------------------
    # Step 3: Hybrid Retrieval
    # ------------------------------------------------------------------
    yield {"event": "thinking", "data": {"step": "retrieving"}}

    es = await get_es()
    retriever = HybridRetriever(es)
    chunks = await retriever.retrieve(rewritten_query, query_vector, filters=filters, top_k=10)

    yield {"event": "thinking", "data": {"step": "retrieving", "found": len(chunks)}}

    if not chunks:
        yield {"event": "error", "data": {"message": "未找到相关文档，请尝试更换关键词或联系管理员扩展知识库。"}}
        return

    # ------------------------------------------------------------------
    # Step 4: Rerank
    # ------------------------------------------------------------------
    yield {"event": "thinking", "data": {"step": "reranking"}}

    reranker = RerankerService()
    passages = [c["chunk_text"] for c in chunks]
    reranked = await reranker.rerank(rewritten_query, passages, top_k=5)
    await reranker.close()

    # Reorder chunks based on reranker indices
    reranked_chunks = []
    for item in reranked:
        idx = item["index"]
        if idx < len(chunks):
            chunk = dict(chunks[idx])
            chunk["rerank_score"] = item.get("score", 0.0)
            chunk["score"] = item.get("score", 0.0)  # promote reranker score
            reranked_chunks.append(chunk)

    yield {"event": "thinking", "data": {"step": "reranking", "kept": len(reranked_chunks)}}

    if not reranked_chunks:
        yield {"event": "error", "data": {"message": "未找到相关文档，请尝试更换关键词或联系管理员扩展知识库。"}}
        return

    # ------------------------------------------------------------------
    # Step 5: Context Assembly
    # ------------------------------------------------------------------
    assembler = ContextAssembler()
    context = assembler.assemble(reranked_chunks)

    # ------------------------------------------------------------------
    # Step 6: Generate (streaming)
    # ------------------------------------------------------------------
    generator = Generator()
    full_response = ""
    token_count = 0

    async for token in generator.generate_stream(context, rewritten_query, history):
        full_response += token
        token_count += 1
        yield {"event": "token", "data": {"content": token}}

    # ------------------------------------------------------------------
    # Step 7: Post-process
    # ------------------------------------------------------------------
    post = PostProcessor(redis)

    # 7a. Extract citations
    clean_response, sources = post.extract_citations(full_response)
    if sources:
        yield {"event": "citation", "data": {"sources": sources}}

    # 7b. Health reminder
    reminder = post.check_health_reminder(query, user_id or "")
    if reminder:
        yield {"event": "reminder", "data": {"message": reminder}}

    # 7c. Cache to FAQ (fire-and-forget)
    # We don't await this — it runs concurrently with the done event
    import asyncio
    asyncio.create_task(post.cache_to_faq(query_vector, clean_response, sources))

    # ------------------------------------------------------------------
    # Done
    # ------------------------------------------------------------------
    yield {
        "event": "done",
        "data": {
            "conversation_id": conversation_id or "",
            "tokens_used": token_count,
        },
    }
