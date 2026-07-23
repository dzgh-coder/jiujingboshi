"""Document loader router — routes document paths to the appropriate loader based on file type.

Supported formats:
- PDF (electronic/scanned auto-detection)
- TXT / Markdown
- HTML / URL
- Image (png, jpg) — placeholder for vision pipeline
"""

from __future__ import annotations

import logging
from pathlib import Path

from langchain_core.documents import Document

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# MIME / extension maps
# ---------------------------------------------------------------------------

PDF_EXTENSIONS = {".pdf"}
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".rst"}
HTML_EXTENSIONS = {".html", ".htm"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}

ALL_SUPPORTED_EXTENSIONS = PDF_EXTENSIONS | TEXT_EXTENSIONS | HTML_EXTENSIONS | IMAGE_EXTENSIONS


def _guess_file_type(file_path: str | Path) -> str:
    """Infer the logical file-type string from the extension."""
    ext = Path(file_path).suffix.lower()
    if ext in PDF_EXTENSIONS:
        return "pdf"
    if ext in TEXT_EXTENSIONS:
        return "text"
    if ext in HTML_EXTENSIONS:
        return "html"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    return "unknown"


# ---------------------------------------------------------------------------
# PDF detection heuristic
# ---------------------------------------------------------------------------

async def _detect_pdf_type(file_path: str) -> str:
    """Return 'electronic' or 'scanned' by checking text yield from pypdf.

    Heuristic: if the average text length per page is < 100 chars,
    the PDF is treated as a scanned document (needs OCR). Otherwise
    it is treated as an electronic PDF suitable for Unstructured.
    """
    try:
        from pypdf import PdfReader
    except ImportError:
        logger.warning("pypdf not installed — falling back to electronic PDF path")
        return "electronic"

    reader = PdfReader(file_path)
    page_count = len(reader.pages)
    if page_count == 0:
        return "electronic"

    total_chars = 0
    for page in reader.pages:
        text = page.extract_text() or ""
        total_chars += len(text.strip())

    avg_chars = total_chars / page_count
    return "scanned" if avg_chars < 100 else "electronic"


# ---------------------------------------------------------------------------
# DocumentLoaderRouter
# ---------------------------------------------------------------------------

class DocumentLoaderRouter:
    """Routes a file to the appropriate loader and returns LangChain Documents."""

    async def load(self, file_path: str, file_type: str | None = None) -> list[Document]:
        """Load documents from *file_path*.

        Parameters
        ----------
        file_path:
            Absolute path to the source file.
        file_type:
            One of ``"pdf"``, ``"text"``, ``"html"``, ``"image"``.
            When ``None`` the type is guessed from the file extension.
        """
        if file_type is None:
            file_type = _guess_file_type(file_path)

        logger.info("Loading %r as type=%s", file_path, file_type)

        if file_type == "pdf":
            pdf_type = await _detect_pdf_type(file_path)
            if pdf_type == "scanned":
                return await _load_scanned(file_path)
            return await _load_electronic(file_path)

        if file_type == "text":
            return await _load_text(file_path)

        if file_type == "html":
            return await _load_html(file_path)

        if file_type == "image":
            return _load_image_placeholder(file_path)

        raise ValueError(f"Unsupported file type: {file_type}")


# ---------------------------------------------------------------------------
# Per-type loader stubs (delegated to specialised modules)
# ---------------------------------------------------------------------------

async def _load_electronic(file_path: str) -> list[Document]:
    from backend.pipelines.ingest.pdf_electronic import load_electronic_pdf

    return await load_electronic_pdf(file_path)


async def _load_scanned(file_path: str) -> list[Document]:
    from backend.pipelines.ingest.pdf_scanned import load_scanned_pdf

    return await load_scanned_pdf(file_path)


async def _load_text(file_path: str) -> list[Document]:
    from langchain_community.document_loaders import TextLoader

    loader = TextLoader(file_path, autodetect_encoding=True)
    docs = loader.load()
    for doc in docs:
        doc.metadata.setdefault("source_path", file_path)
        doc.metadata.setdefault("file_type", "text")
    return docs


async def _load_html(file_path: str) -> list[Document]:
    from langchain_community.document_loaders import WebBaseLoader

    # WebBaseLoader accepts both local file:// URIs and remote URLs
    uri = file_path if "://" in file_path else f"file:///{file_path.replace(chr(92), '/')}"
    loader = WebBaseLoader(uri)
    docs = loader.load()
    for doc in docs:
        doc.metadata.setdefault("source_path", file_path)
        doc.metadata.setdefault("file_type", "html")
    return docs


def _load_image_placeholder(file_path: str) -> list[Document]:
    """Return a placeholder Document — the vision pipeline handles images separately."""
    logger.info("Image %r — returning placeholder (vision pipeline handles separately)", file_path)
    return [
        Document(
            page_content="",
            metadata={
                "source_path": file_path,
                "file_type": "image",
                "placeholder": True,
            },
        )
    ]
