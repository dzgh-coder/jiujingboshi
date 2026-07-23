"""End-to-end ingest pipeline — assembles all stages.

Flow: Load → Clean → Structure → Chunk → ContextEnrich → Embed → Index

Usage::

    result = await run_ingest_pipeline(
        source_path="/path/to/doc.pdf",
        source_type="user_upload",
        metadata={"title": "中国白酒品鉴指南", "author": "张某某", "year": 2023},
    )
    # {"document_id": "doc_xxx", "chunk_count": 15, "status": "ok"}
"""

from __future__ import annotations

import logging
from uuid import uuid4

from backend.core.config import get_settings
from backend.core.dependencies import get_es

logger = logging.getLogger(__name__)
settings = get_settings()


async def run_ingest_pipeline(
    source_path: str,
    source_type: str,
    metadata: dict,
) -> dict:
    """Run the full ingest pipeline on a single document.

    Parameters
    ----------
    source_path:
        Path to the source file (PDF, TXT, HTML, etc.).
    source_type:
        One of ``"prebuilt"``, ``"scraped"``, ``"user_upload"``.
    metadata:
        Document-level metadata::

            {
                "title": str,
                "author": str,
                "year": int,
                "alcohol_type": str,  # e.g. "baijiu"
                "category": str,      # e.g. "brewing"
                "keywords": list[str],
                "source_url": str,
            }

    Returns
    -------
    dict
        ``{"document_id": str, "chunk_count": int, "status": str}``
    """
    # ------------------------------------------------------------------
    # Step 1: Load
    # ------------------------------------------------------------------
    from backend.pipelines.ingest.loaders import DocumentLoaderRouter

    router = DocumentLoaderRouter()
    docs = await router.load(source_path)

    if not docs:
        logger.warning("No documents loaded from %r", source_path)
        return {"document_id": "", "chunk_count": 0, "status": "empty"}

    # ------------------------------------------------------------------
    # Step 2: Clean
    # ------------------------------------------------------------------
    from backend.pipelines.ingest.cleaner import TextCleaner

    cleaner = TextCleaner()
    docs = await cleaner.clean_documents(docs)

    # Rebuild full text after cleaning
    full_text = "\n".join(doc.page_content for doc in docs if doc.page_content.strip())

    if not full_text.strip():
        logger.warning("Empty text after cleaning for %r", source_path)
        return {"document_id": "", "chunk_count": 0, "status": "empty_after_clean"}

    # ------------------------------------------------------------------
    # Step 3: Structure analysis
    # ------------------------------------------------------------------
    from backend.pipelines.ingest.structure_analyzer import StructureAnalyzer

    analyzer = StructureAnalyzer()
    doc_title = metadata.get("title", "")
    doc_tree = await analyzer.analyze(docs, title=doc_title)

    # ------------------------------------------------------------------
    # Step 4: Chunk
    # ------------------------------------------------------------------
    from backend.pipelines.ingest.chunker import SmartChunker

    chunker = SmartChunker(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    raw_chunks = await chunker.chunk(doc_tree, full_text)

    if not raw_chunks:
        logger.warning("No chunks produced for %r", source_path)
        return {"document_id": "", "chunk_count": 0, "status": "no_chunks"}

    # ------------------------------------------------------------------
    # Step 5: Context enrichment
    # ------------------------------------------------------------------
    from backend.pipelines.ingest.context_enricher import (
        EnricherRouter,
    )

    # Augment metadata with source info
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

    # ------------------------------------------------------------------
    # Step 6: Embed & Index
    # ------------------------------------------------------------------
    from backend.pipelines.ingest.embedder import ESIndexWriter

    es = await get_es()
    writer = ESIndexWriter(es)

    doc_id = f"doc_{uuid4().hex[:12]}"

    # Index chunks
    for _, meta in enriched_chunks:
        meta["document_id"] = doc_id

    chunk_ids = await writer.embed_and_index_chunks(enriched_chunks)

    # Index document summary
    summary = _build_summary(doc_tree, full_text)
    await writer.index_document_summary(
        doc_id=doc_id,
        title=doc_title or source_path,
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

    return {
        "document_id": doc_id,
        "chunk_count": len(chunk_ids),
        "status": "ok",
    }


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _build_summary(doc_tree: "DocNode", full_text: str) -> str:  # noqa: F821
    """Build a simple summary by taking the first few paragraphs.

    A production implementation might use an LLM to generate this.
    """
    from backend.pipelines.ingest.structure_analyzer import DocNode

    all_paras: list[str] = []

    def _collect(node: DocNode) -> None:
        all_paras.extend(node.paragraphs)
        for child in node.children:
            _collect(child)

    _collect(doc_tree)

    # Take first 3 paragraphs, truncate each to 200 chars
    summary_paras = all_paras[:3]
    summary_parts = [p[:200] for p in summary_paras]
    summary = "。".join(summary_parts)
    if not summary:
        summary = full_text[:500]
    return summary
