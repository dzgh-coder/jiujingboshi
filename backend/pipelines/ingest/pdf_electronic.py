"""Electronic (text-based) PDF loader using Unstructured with hi_res strategy.

Supports dual-column layouts via ``layout_detection``.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from langchain_core.documents import Document

logger = logging.getLogger(__name__)


async def load_electronic_pdf(file_path: str) -> list[Document]:
    """Load an electronic PDF via Unstructured with ``hi_res`` partitioning.

    Returns a list of LangChain ``Document`` objects where each document
    corresponds to a semantically-detected element (paragraph, heading, list, etc.)
    """
    from unstructured.partition.pdf import partition_pdf

    logger.info("Loading electronic PDF with Unstructured hi_res: %s", file_path)

    elements = partition_pdf(
        filename=file_path,
        strategy="hi_res",
        detect_language=True,
        include_page_breaks=True,
    )

    documents: list[Document] = []
    for el in elements:
        text = str(el).strip()
        if not text:
            continue
        meta = {
            "source_path": file_path,
            "file_type": "pdf",
            "pdf_type": "electronic",
            "element_type": el.category if hasattr(el, "category") else None,
            "page_number": getattr(el.metadata, "page_number", None) if el.metadata else None,
        }
        documents.append(Document(page_content=text, metadata=meta))

    logger.info("Unstructured extracted %d elements from %s", len(documents), file_path)
    return documents
