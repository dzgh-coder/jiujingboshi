"""Document structure analyser — builds a tree of headings and paragraphs.

Uses regex-based heading detection for Chinese and English patterns
(e.g. "第一章", "1.1", "## Section") and constructs a ``DocNode`` tree.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from langchain_core.documents import Document

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Heading regex patterns (ordered by priority)
# ---------------------------------------------------------------------------

_HEADING_PATTERNS: list[tuple[re.Pattern[str], int]] = [
    # "第X章" / "第X节" / "第X篇"
    (re.compile(r"^第[一二三四五六七八九十百千\d]+[章节篇部]"), 1),
    # "第一章 标题" already caught above; bare "X.Y" for western-style sections
    (re.compile(r"^\d+(\.\d+)*\s+\S"), 2),
    # Markdown "### H3", "## H2", "# H1"
    (re.compile(r"^#{1,6}\s+"), 0),  # level adjusted by count of #
    # "一、" / "二、" / "(一)" / "（一）" / "1." / "(1)"
    (re.compile(r"^[（(]?[一二三四五六七八九十百千]+[）)]?\s*[、,，]"), 3),
    (re.compile(r"^[（(]?\d+[）)]?\s*[、,，.]"), 3),
    # All-caps short lines (likely English headings)
    (re.compile(r"^[A-Z][A-Z\s-]{3,}$"), 2),
]


def _detect_heading(text: str) -> int | None:
    """Return heading level (1-3) or ``None`` if *text* is not a heading."""
    stripped = text.strip()
    if not stripped:
        return None

    # Special case: markdown heading levels
    md_match = re.match(r"^(#{1,6})\s+", stripped)
    if md_match:
        level = len(md_match.group(1))  # # → 1, ## → 2, ### → 3
        return min(level, 3)

    # Try each pattern in priority order
    for pattern, default_level in _HEADING_PATTERNS:
        if pattern.match(stripped):
            return default_level

    return None


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class DocNode:
    """A node in the document structure tree.

    Parameters
    ----------
    title:
        The heading text (or document title for the root node).
    level:
        Heading level: 0 = document root, 1 = H1, 2 = H2, 3 = H3.
    children:
        Child ``DocNode`` instances forming the tree.
    paragraphs:
        Plain-text paragraphs that belong directly to this section.
    metadata:
        Arbitrary metadata key-value pairs attached to this node.
    """

    title: str
    level: int = 0
    children: list[DocNode] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)

    def flatten(self) -> list[DocNode]:
        """Return a depth-first flat list of all nodes (pre-order traversal)."""
        result = [self]
        for child in self.children:
            result.extend(child.flatten())
        return result

    def to_dict(self) -> dict:
        """Serialize to a plain dict for debugging / JSON output."""
        return {
            "title": self.title,
            "level": self.level,
            "paragraphs": self.paragraphs,
            "metadata": self.metadata,
            "children": [c.to_dict() for c in self.children],
        }


# ---------------------------------------------------------------------------
# StructureAnalyzer
# ---------------------------------------------------------------------------

class StructureAnalyzer:
    """Analyse a list of Documents to build a doc structure tree."""

    async def analyze(self, docs: list[Document], title: str = "") -> DocNode:
        """Analyse *docs* and return the root ``DocNode``.

        Parameters
        ----------
        docs:
            LangChain Documents as produced by the loader stage.
        title:
            Optional document-level title. If empty, the first detected H1
            heading is used as the root title.
        """
        # Collapse all page_content into one flat text with metadata tracking
        full_text_parts: list[str] = []
        for doc in docs:
            text = doc.page_content.strip()
            if text:
                full_text_parts.append(text)

        # Also build a flat list of (paragraph_text, metadata) pairs
        paragraphs: list[str] = []
        for part in full_text_parts:
            for line in part.splitlines():
                stripped = line.strip()
                if stripped:
                    paragraphs.append(stripped)

        if not paragraphs:
            return DocNode(title=title or "Untitled")

        # Collect document metadata from the first document
        doc_metadata = docs[0].metadata.copy() if docs else {}

        # Build tree
        root = DocNode(title=title or paragraphs[0], level=0, metadata=doc_metadata)
        stack: list[DocNode] = [root]

        for para in paragraphs:
            heading_level = _detect_heading(para)

            if heading_level is not None:
                # Pop until we find a node with a level < heading_level
                while len(stack) > 1 and stack[-1].level >= heading_level:
                    stack.pop()

                node = DocNode(title=para, level=heading_level, metadata=doc_metadata)
                stack[-1].children.append(node)
                stack.append(node)
            else:
                # It is a regular paragraph — attach to current deepest node
                stack[-1].paragraphs.append(para)

        logger.info("StructureAnalyzer built tree with %d nodes", len(root.flatten()))
        return root
