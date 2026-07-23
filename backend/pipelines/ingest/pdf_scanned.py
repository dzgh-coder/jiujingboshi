"""Scanned (image-based) PDF loader using pdf2image + PaddleOCR.

OCR is performed per page at 300 DPI.
PaddleOCR is imported lazily — the dependency is only needed when
actually processing scanned PDFs.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from langchain_core.documents import Document

logger = logging.getLogger(__name__)


async def load_scanned_pdf(file_path: str) -> list[Document]:
    """Convert scanned PDF pages to images (300 DPI), run PaddleOCR, return Documents.

    Parameters
    ----------
    file_path:
        Absolute path to the scanned PDF file.

    Returns
    -------
    list[Document]
        One Document per page, with ``page_content`` containing the recognised text.
    """
    try:
        from pdf2image import convert_from_path
    except ImportError:
        raise ImportError(
            "pdf2image is required to process scanned PDFs. "
            "Install with: pip install pdf2image"
        )

    try:
        from paddleocr import PaddleOCR
    except ImportError:
        raise ImportError(
            "PaddleOCR is required to process scanned PDFs. "
            "Install with: pip install paddleocr"
        )

    logger.info("Loading scanned PDF with PaddleOCR: %s", file_path)

    # Convert PDF pages to images at 300 DPI
    images = convert_from_path(file_path, dpi=300)
    logger.info("Converted %d pages to images", len(images))

    # Initialise PaddleOCR once
    ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)

    documents: list[Document] = []
    for page_num, image in enumerate(images, start=1):
        # Save image to a temporary file for PaddleOCR
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            image.save(tmp.name, "PNG")
            tmp_path = tmp.name

        try:
            result = ocr.ocr(tmp_path, cls=True)
        finally:
            Path(tmp_path).unlink(missing_ok=True)

        # result is list[list[list[[x1,y1],...,[x4,y4]],[text,confidence]]] or None
        lines: list[str] = []
        if result and result[0]:
            for line in result[0]:
                text = line[1][0] if len(line) > 1 else ""
                if text.strip():
                    lines.append(text.strip())

        page_text = "\n".join(lines)
        documents.append(
            Document(
                page_content=page_text,
                metadata={
                    "source_path": file_path,
                    "file_type": "pdf",
                    "pdf_type": "scanned",
                    "page_number": page_num,
                },
            )
        )

    logger.info("PaddleOCR extracted text from %d pages", len(documents))
    return documents
