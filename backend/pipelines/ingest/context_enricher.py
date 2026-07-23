"""Context enrichment — enriches chunk text with document-level context.

Supports a template-based enricher (fast, rule-based) and an LLM-based
enricher (for low-quality documents). The ``EnricherRouter`` scores
document structure quality and selects the appropriate strategy.

Scoring dimensions (max 100):
- Heading clarity ...... 40%
- Paragraph boundaries . 35%
- Metadata richness .... 25%
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from backend.core.config import get_settings
from backend.pipelines.ingest.chunker import Chunk
from backend.pipelines.ingest.structure_analyzer import DocNode

logger = logging.getLogger(__name__)
settings = get_settings()


# ======================================================================
# ABC
# ======================================================================

class ContextEnricher(ABC):
    """Abstract base class for chunk context enrichment strategies."""

    @abstractmethod
    async def enrich(
        self, chunk: Chunk, doc_tree: DocNode, doc_metadata: dict
    ) -> str:
        """Return enriched chunk text with context prefix."""


# ======================================================================
# TemplateContextEnricher
# ======================================================================

class TemplateContextEnricher(ContextEnricher):
    """Injects structured context via a fixed template.

    Output format::

        [文档] {title} | 作者: {author} | 出版: {year}
        [章节] {section_path}
        [类别] {alcohol_type} > {category}
        [上文衔接] ...{prev_chunk_last_sentence}
        [内容] {chunk.text}
    """

    async def enrich(
        self, chunk: Chunk, doc_tree: DocNode, doc_metadata: dict
    ) -> str:
        parts: list[str] = []

        # --- [文档] line ---
        doc_title = doc_metadata.get("title") or doc_tree.title or "未知文档"
        author = doc_metadata.get("author", "")
        year = doc_metadata.get("year", "")
        doc_line = f"[文档] {doc_title}"
        extras = []
        if author:
            extras.append(f"作者: {author}")
        if year:
            extras.append(f"出版: {year}")
        if extras:
            doc_line += " | " + " | ".join(extras)
        parts.append(doc_line)

        # --- [章节] line ---
        if chunk.section_path:
            parts.append(f"[章节] {chunk.section_path}")

        # --- [类别] line ---
        alcohol_type = doc_metadata.get("alcohol_type", "")
        category = doc_metadata.get("category", "")
        if alcohol_type or category:
            cat_line = "[类别]"
            if alcohol_type:
                cat_line += f" {alcohol_type}"
            if category:
                cat_line += f" > {category}"
            parts.append(cat_line.strip())

        # --- [上文衔接] line ---
        if chunk.prev_chunk_id is not None:
            # We only have the current chunk's text; the "previous last sentence"
            # is approximated by a generic marker. The actual linking is done
            # by the prev/next chunk IDs in ES metadata.
            prev_line = "[上文衔接] [链接到前一文本块]"
            parts.append(prev_line)

        # --- [内容] line ---
        parts.append(f"[内容] {chunk.text}")

        return "\n".join(parts)


# ======================================================================
# LLMContextEnricher
# ======================================================================

class LLMContextEnricher(ContextEnricher):
    """Uses an LLM to generate a natural-language context prefix.

    Only invoked when the ``TemplateContextEnricher`` is deemed
    unsuitable (score below threshold). The LLM prompt instructs the
    model to produce a brief context prefix based on document metadata
    and section structure.
    """

    SYSTEM_PROMPT = (
        "你是酒经博士的文档上下文生成助手。"
        "请根据提供的文档结构信息和文本块内容，生成一个简洁的上下文前缀（2-3句话），"
        "说明本文档是什么、当前章节在文档中的位置、以及这段文本的主题。"
    )

    async def enrich(
        self, chunk: Chunk, doc_tree: DocNode, doc_metadata: dict
    ) -> str:
        # Lazy import to avoid hard dependency at module level
        from langchain_deepseek import ChatDeepSeek
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = ChatDeepSeek(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.0,
        )

        doc_title = doc_metadata.get("title") or doc_tree.title or "未知文档"
        section = chunk.section_path or "未知章节"
        cat_info = (
            f"{doc_metadata.get('alcohol_type', '')} > {doc_metadata.get('category', '')}"
        )

        user_text = (
            f"文档标题: {doc_title}\n"
            f"类别: {cat_info}\n"
            f"章节路径: {section}\n"
            f"文档作者: {doc_metadata.get('author', '未知')}\n"
            f"出版年份: {doc_metadata.get('year', '未知')}\n\n"
            f"文本块内容:\n{chunk.text[:500]}\n\n"
            "请生成一个简洁的上下文前缀（2-3句话中文）。"
        )

        messages = [
            SystemMessage(content=self.SYSTEM_PROMPT),
            HumanMessage(content=user_text),
        ]
        response = await llm.ainvoke(messages)
        prefix = response.content.strip()

        return f"[上下文]\n{prefix}\n\n{chunk.text}"


# ======================================================================
# EnricherRouter
# ======================================================================

class EnricherRouter:
    """Score document structure quality and route to the best enricher.

    Parameters
    ----------
    threshold:
        Structures scoring >= *threshold* use ``TemplateContextEnricher``;
        those below use ``LLMContextEnricher``.
    """

    def __init__(self, threshold: float | None = None) -> None:
        self.threshold = threshold if threshold is not None else settings.context_enricher_threshold

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------

    def evaluate(self, doc_tree: DocNode, doc_metadata: dict) -> float:
        """Score document structure quality from 0 to 100.

        Dimensions:
        - Heading clarity (40%): based on heading count and depth
        - Paragraph boundaries (35%): based on paragraph count
        - Metadata richness (25%): based on presence of key metadata fields
        """
        # -- Heading clarity (0-40) --
        all_nodes = doc_tree.flatten()
        heading_nodes = [n for n in all_nodes if n.level > 0]
        if heading_nodes:
            # More headings and deeper structure = better
            max_depth = max(n.level for n in heading_nodes)
            depth_score = min(max_depth / 3.0, 1.0)  # cap at depth 3
            heading_score = 40.0 * depth_score
        else:
            # No headings detected
            heading_score = 0.0

        # -- Paragraph boundaries (0-35) --
        # Good docs have well-separated paragraphs
        total_paras = sum(len(n.paragraphs) for n in all_nodes)
        if total_paras >= 5:
            para_score = 35.0
        elif total_paras >= 2:
            para_score = 35.0 * (total_paras / 5.0)
        else:
            para_score = 0.0

        # -- Metadata richness (0-25) --
        meta_fields = 0
        for key in ("title", "author", "year", "alcohol_type", "category", "keywords"):
            if doc_metadata.get(key):
                meta_fields += 1
        meta_score = 25.0 * (meta_fields / 6.0)

        total = heading_score + para_score + meta_score
        logger.debug(
            "EnricherRouter score=%.1f (heading=%.1f, para=%.1f, meta=%.1f)",
            total, heading_score, para_score, meta_score,
        )
        return total

    def select(self, score: float) -> ContextEnricher:
        """Return the appropriate enricher for *score*."""
        if score >= self.threshold:
            logger.info("Score %.1f >= threshold %.1f → TemplateContextEnricher", score, self.threshold)
            return TemplateContextEnricher()
        logger.info("Score %.1f < threshold %.1f → LLMContextEnricher", score, self.threshold)
        return LLMContextEnricher()
