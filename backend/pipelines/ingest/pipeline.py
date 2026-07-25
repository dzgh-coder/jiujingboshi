# ============================================================================
# 模块: ingest/pipeline.py — 文档入库流水线编排器
# ============================================================================
# 【功能】将文档 (PDF/TXT/MD/HTML) 经过 7 个处理阶段入库到 Elasticsearch。
#         这是知识库"构建"流水线的入口。
#
# 【流水线步骤】
#   源文件 → [1.Load加载] → [2.Clean清洗] → [3.Structure结构分析] →
#   [4.Chunk分块] → [5.Enrich上下文注入] → [6.Embed嵌入] → [7.Index索引]
#
# 【与 query pipeline 的关系】
#   - ingest pipeline: 离线构建索引 (文档→ES), 周期性/事件驱动 运行
#   - query pipeline: 在线检索问答 (ES→生成), 用户请求驱动 运行
#   两者通过 ES 知识库间接耦合。
#
# 【引用】
#   - 被 seed_data/seed_loader.py 调用 (预置种子数据入库)
#   - 未来会在审核通过后自动触发 (knowledge_document → ingest pipeline)
#
# 【技术栈】LangChain Documents + 自定义 Chunk/Embed/Index 组件 + ES 8.x
# ============================================================================

from __future__ import annotations

import logging
from uuid import uuid4

from backend.core.config import get_settings
from backend.core.dependencies import get_es

logger = logging.getLogger(__name__)
settings = get_settings()


async def run_ingest_pipeline(
    source_path: str, source_type: str, metadata: dict,
) -> dict:
    """执行完整文档入库流水线

    【参数】
      source_path: 源文件路径 (PDF/TXT/MD/HTML/图片)
      source_type: "prebuilt"(预置) | "scraped"(抓取) | "user_upload"(用户上传)
      metadata: {
        title, author, year, alcohol_type, category, keywords, source_url
      }

    【返回】{"document_id": "doc_xxx", "chunk_count": 15, "status": "ok"}
      失败时 status 为 "empty"/"empty_after_clean"/"no_chunks"

    【各阶段的延迟导入】在函数内 import 而非文件顶部 import，原因是:
      - 避免启动时的循环依赖 (如 ingest 组件需要 config, config 不依赖 ingest)
      - 避免未安装依赖 (如 PaddleOCR) 阻止模块被导入
    """
    # ====================================================================
    # Step 1: Load — 根据文件类型选择加载器
    # ====================================================================
    from backend.pipelines.ingest.loaders import DocumentLoaderRouter

    router = DocumentLoaderRouter()
    docs = await router.load(source_path)

    if not docs:
        logger.warning("No documents loaded from %r", source_path)
        return {"document_id": "", "chunk_count": 0, "status": "empty"}

    # ====================================================================
    # Step 2: Clean — 标准化文本 (去HTML/去锅炉板/统一空白)
    # ====================================================================
    from backend.pipelines.ingest.cleaner import TextCleaner

    cleaner = TextCleaner()
    docs = await cleaner.clean_documents(docs)

    full_text = "\n".join(doc.page_content for doc in docs if doc.page_content.strip())

    if not full_text.strip():
        logger.warning("Empty text after cleaning for %r", source_path)
        return {"document_id": "", "chunk_count": 0, "status": "empty_after_clean"}

    # ====================================================================
    # Step 3: Structure Analysis — 识别标题层级构建文档树
    # ====================================================================
    from backend.pipelines.ingest.structure_analyzer import StructureAnalyzer

    analyzer = StructureAnalyzer()
    doc_title = metadata.get("title", "")
    doc_tree = await analyzer.analyze(docs, title=doc_title)

    # ====================================================================
    # Step 4: Chunk — 按段落边界+语义断点切分成块
    # ====================================================================
    from backend.pipelines.ingest.chunker import SmartChunker

    chunker = SmartChunker(
        chunk_size=settings.chunk_size,       # 800 tokens
        chunk_overlap=settings.chunk_overlap, # 100 tokens
    )
    raw_chunks = await chunker.chunk(doc_tree, full_text)

    if not raw_chunks:
        logger.warning("No chunks produced for %r", source_path)
        return {"document_id": "", "chunk_count": 0, "status": "no_chunks"}

    # ====================================================================
    # Step 5: Context Enrichment — 注入文档级上下文到每个 chunk
    # 【决策】EnricherRouter 按文档结构评分选择策略:
    #   评分 ≥ 70 → TemplateContextEnricher (规则模板, 快且免费)
    #   评分 < 70 → LLMContextEnricher (LLM生成, 慢但有创造性)
    # ====================================================================
    from backend.pipelines.ingest.context_enricher import EnricherRouter

    enriched_metadata = {
        "title": doc_title,
        "author": metadata.get("author", ""),
        "year": metadata.get("year", ""),
        "alcohol_type": metadata.get("alcohol_type", ""),
        "category": metadata.get("category", ""),
        "keywords": metadata.get("keywords", []),
        "source_type": source_type,
        "source_url": metadata.get("source_url", ""),
    }

    enricher_router = EnricherRouter()
    score = enricher_router.evaluate(doc_tree, enriched_metadata)
    enricher = enricher_router.select(score)

    enriched_chunks: list[tuple[str, dict]] = []
    for i, chunk in enumerate(raw_chunks):
        enriched_text = await enricher.enrich(chunk, doc_tree, enriched_metadata)
        chunk_meta = {
            "section_path": chunk.section_path,
            "prev_chunk_id": chunk.prev_chunk_id,
            "next_chunk_id": chunk.next_chunk_id,
            "chunk_index": i,
            **enriched_metadata,
        }
        enriched_chunks.append((enriched_text, chunk_meta))

    # ====================================================================
    # Step 6: Embed & Index — 向量化 + 写入 ES
    # ====================================================================
    from backend.pipelines.ingest.embedder import ESIndexWriter

    es = await get_es()
    writer = ESIndexWriter(es)

    doc_id = f"doc_{uuid4().hex[:12]}"  # 生成唯一文档 ID

    # 设置每个 chunk 的 document_id
    for _, meta in enriched_chunks:
        meta["document_id"] = doc_id

    # 批量嵌入 + 索引到 jjb_chunks
    chunk_ids = await writer.embed_and_index_chunks(enriched_chunks)

    # 索引文档摘要到 jjb_documents
    summary = _build_summary(doc_tree, full_text)
    await writer.index_document_summary(
        doc_id=doc_id, title=doc_title or source_path,
        summary=summary,
        metadata={
            **enriched_metadata,
            "chunk_count": len(chunk_ids),
            "status": "published" if source_type == "prebuilt" else "pending_review",
        },
    )

    logger.info(
        "Ingest pipeline complete for %r: doc_id=%s, chunks=%d",
        source_path, doc_id, len(chunk_ids),
    )

    return {"document_id": doc_id, "chunk_count": len(chunk_ids), "status": "ok"}


def _build_summary(doc_tree: "DocNode", full_text: str) -> str:
    """构建文档摘要 — 取前 3 段，每段 ≤200 字符

    【原理】简单的启发式摘要生成:
      - 深度优先遍历文档树，收集所有段落
      - 取前 3 段的前 200 字符
      - 用"。"拼接
      生产环境可用 LLM 生成更好的摘要。
    """
    from backend.pipelines.ingest.structure_analyzer import DocNode

    all_paras: list[str] = []

    def _collect(node: DocNode) -> None:
        all_paras.extend(node.paragraphs)
        for child in node.children:
            _collect(child)

    _collect(doc_tree)

    summary_paras = all_paras[:3]
    summary_parts = [p[:200] for p in summary_paras]
    summary = "。".join(summary_parts)
    if not summary:
        summary = full_text[:500]
    return summary
