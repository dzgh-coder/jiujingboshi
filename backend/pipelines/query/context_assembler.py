"""Context Assembler: deduplicates, orders, and truncates retrieved chunks for the LLM context window."""

from backend.core.config import get_settings

settings = get_settings()


class ContextAssembler:
    """Assemble retrieved chunks into a single context string for the LLM.

    - Deduplicates by (document_id, section_path) — keeps the highest-scored chunk
    - Truncates to max_tokens using a simple character-based heuristic
    """

    def __init__(self, max_tokens: int | None = None):
        self.max_tokens = max_tokens or settings.context_max_tokens

    def assemble(self, chunks: list[dict]) -> str:
        """Build a context string from a list of chunk dicts.

        Each chunk dict must have: {"chunk_text": str, "metadata": dict, "score": float}
        """
        if not chunks:
            return ""

        # 1. Deduplicate by (document_id, section_path)
        seen: set[tuple[str, str]] = set()
        deduped: list[dict] = []
        # Sort by score descending before dedup so we keep the best
        sorted_chunks = sorted(chunks, key=lambda c: c.get("score", 0.0), reverse=True)
        for chunk in sorted_chunks:
            meta = chunk.get("metadata", {})
            doc_id = meta.get("document_id", "")
            section = meta.get("section_path", "")
            key = (str(doc_id), str(section))
            if key not in seen:
                seen.add(key)
                deduped.append(chunk)

        # 2. Assemble context string with source labelling
        parts: list[str] = []
        token_estimate = 0
        # Approximate: 1 token ~ 2 Chinese characters or ~3 English chars
        chars_per_token = 2

        for i, chunk in enumerate(deduped):
            meta = chunk.get("metadata", {})
            chunk_text = chunk.get("chunk_text", "")

            # Build a labelled block
            source_label = self._build_source_label(i + 1, meta)
            block = f"{source_label}\n{chunk_text}\n"

            # Estimate tokens in this block
            block_tokens = len(block) / chars_per_token

            if token_estimate + block_tokens > self.max_tokens:
                # Truncate this last block to fit
                remaining_tokens = self.max_tokens - token_estimate
                remaining_chars = int(remaining_tokens * chars_per_token)
                if remaining_chars > len(source_label) + 20:
                    truncated_text = block[:remaining_chars] + "..."
                    parts.append(truncated_text)
                break

            parts.append(block)
            token_estimate += block_tokens

        return "\n".join(parts).strip()

    @staticmethod
    def _build_source_label(index: int, metadata: dict) -> str:
        """Build a labeled source header for a chunk."""
        doc_title = metadata.get("title", metadata.get("document_title", "未知文档"))
        section = metadata.get("section_path", "")
        alcohol_type = metadata.get("alcohol_type", "")
        category = metadata.get("category", "")

        label = f"[{index}] 文档: {doc_title}"
        if section:
            label += f" | 章节: {section}"
        if alcohol_type:
            label += f" | 类型: {alcohol_type}"
        if category:
            label += f" | 分类: {category}"
        return label
