"""Smart chunker — splits document text into overlapping chunks at paragraph boundaries.

Respects natural paragraph boundaries first, then falls back to semantic
breakpoints (sentence-ending punctuation) within large paragraphs.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from uuid import uuid4

from backend.pipelines.ingest.structure_analyzer import DocNode

logger = logging.getLogger(__name__)

# Sentence-ending characters for Chinese + English
_SENTENCE_ENDS = re.compile(r"[。！？.!?\n]")

# Approximate token count for Chinese text: ~1.5 chars per token (conservative)
_CHARS_PER_TOKEN = 1.5


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------

@dataclass
class Chunk:
    """A single chunk produced by the smart chunker.

    Attributes
    ----------
    text:
        The chunk's text content.
    start_idx:
        Character offset in the full document text where this chunk begins.
    end_idx:
        Character offset in the full document text where this chunk ends.
    section_path:
        Human-readable section breadcrumb, e.g. ``"第一章 > 1.1 茅台"``.
    prev_chunk_id:
        UUID of the preceding chunk (or ``None`` for the first chunk).
    next_chunk_id:
        UUID of the following chunk (or ``None`` for the last chunk).
    """

    text: str
    start_idx: int
    end_idx: int
    section_path: str
    prev_chunk_id: str | None
    next_chunk_id: str | None


# ---------------------------------------------------------------------------
# SmartChunker
# ---------------------------------------------------------------------------

class SmartChunker:
    """Chunk document text respecting paragraph boundaries and semantic breaks.

    Parameters
    ----------
    chunk_size:
        Target chunk size in tokens.
    chunk_overlap:
        Number of tokens to overlap between consecutive chunks
        (implemented as last N characters from previous chunk).
    """

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 100) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        # character-level equivalents
        self._chunk_chars = int(chunk_size * _CHARS_PER_TOKEN)
        self._overlap_chars = int(chunk_overlap * _CHARS_PER_TOKEN)

    async def chunk(self, doc_tree: DocNode, full_text: str) -> list[Chunk]:
        """Split *full_text* into a sequence of ``Chunk`` objects.

        Parameters
        ----------
        doc_tree:
            The document structure tree (from ``StructureAnalyzer``).
        full_text:
            The complete document text (used to compute character offsets).
        """
        # Collect paragraphs with their section paths
        paragraphs_with_paths = self._collect_paragraphs(doc_tree)

        if not paragraphs_with_paths:
            logger.warning("No paragraphs to chunk — returning empty list")
            return []

        # Build chunks by accumulating paragraphs
        chunks: list[Chunk] = []
        current_text = ""
        current_start_idx = 0
        current_section_path = ""

        for section_path, para in paragraphs_with_paths:
            # If adding this paragraph would exceed the chunk limit and we
            # already have content, finalise the current chunk.
            if current_text and self._char_count(current_text + para) > self._chunk_chars and self._char_count(current_text) > self._chunk_chars * 0.3:
                chunk = self._make_chunk(current_text, current_start_idx, current_section_path)
                chunks.append(chunk)

                # Overlap: keep last N chars for context bridging
                overlap_text = self._tail_chars(current_text, self._overlap_chars)
                current_text = overlap_text + para
                # Estimate start idx of overlap in the original text
                current_start_idx = current_start_idx + max(0, len(chunks[-1].text) - len(overlap_text))
                current_section_path = section_path
                continue

            # Accumulate paragraph
            if not current_text:
                current_start_idx = self._find_offset(full_text, para, current_start_idx)
                current_section_path = section_path
                current_text = para
            else:
                current_text += "\n" + para
                if not current_section_path:
                    current_section_path = section_path

            # Handle very large paragraphs — split at sentence boundaries
            while self._char_count(current_text) > self._chunk_chars * 1.2:
                split_point = self._find_split_point(current_text)
                chunk_text = current_text[:split_point].strip()
                if chunk_text:
                    chunk = self._make_chunk(chunk_text, current_start_idx, current_section_path)
                    chunks.append(chunk)

                current_text = current_text[split_point:].strip()
                current_start_idx = current_start_idx + split_point

        # Flush the last chunk
        if current_text.strip():
            chunk = self._make_chunk(current_text, current_start_idx, current_section_path)
            chunks.append(chunk)

        # Link chunks
        for i in range(len(chunks)):
            if i > 0:
                chunks[i].prev_chunk_id = chunks[i - 1]._id  # type: ignore[attr-defined]
            if i < len(chunks) - 1:
                chunks[i].next_chunk_id = chunks[i + 1]._id  # type: ignore[attr-defined]

        logger.info("SmartChunker produced %d chunks from doc tree", len(chunks))
        return chunks

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _collect_paragraphs(self, node: DocNode, path_prefix: str = "") -> list[tuple[str, str]]:
        """Walk the tree depth-first, yielding (section_path, paragraph_text) pairs."""
        result: list[tuple[str, str]] = []

        current_path = f"{path_prefix} > {node.title}" if path_prefix else node.title

        for para in node.paragraphs:
            result.append((current_path, para))

        for child in node.children:
            result.extend(self._collect_paragraphs(child, current_path))

        return result

    def _make_chunk(self, text: str, start_idx: int, section_path: str) -> Chunk:
        chunk = Chunk(
            text=text.strip(),
            start_idx=start_idx,
            end_idx=start_idx + len(text),
            section_path=section_path,
            prev_chunk_id=None,
            next_chunk_id=None,
        )
        chunk._id = uuid4().hex  # type: ignore[attr-defined]
        return chunk

    def _find_offset(self, full_text: str, needle: str, start_hint: int) -> int:
        """Find the character offset of *needle* in *full_text*, starting from *start_hint*."""
        idx = full_text.find(needle, start_hint)
        if idx == -1:
            idx = full_text.find(needle)
        return idx if idx != -1 else start_hint

    def _find_split_point(self, text: str) -> int:
        """Find the best sentence boundary within the chunk character limit."""
        limit = self._chunk_chars
        for m in _SENTENCE_ENDS.finditer(text):
            pos = m.end()
            if pos >= limit:
                return pos
        # Fallback: split at limit chars
        return min(limit, len(text))

    @staticmethod
    def _char_count(text: str) -> int:
        """Approximate token count via character count / ratio."""
        return len(text)

    @staticmethod
    def _tail_chars(text: str, n: int) -> str:
        """Return up to the last *n* characters of *text*."""
        return text[-n:] if len(text) > n else text
