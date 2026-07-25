# ============================================================================
# 模块: ingest/pdf_electronic.py — 电子 PDF 加载 (Unstructured)
# ============================================================================
# 【功能】用 Unstructured 库的 hi_res 策略解析电子 PDF。
#         支持双栏布局检测和语义元素识别。
#
# 【原理】Unstructured 库的 partition_pdf("hi_res"):
#   - 用 pdfminer + pdf2image 双重解析 → 文字层+布局层
#   - detect_language=True → 自动识别中英文
#   - include_page_breaks=True → 保留分页信息
#   - 输出: Element 对象列表 (paragraph, heading, list_item 等)
#
# 【eleectronic vs scanned】
#   electronic PDF: 有文字层，Unstructured 直接提取
#   scanned PDF: 纯图片，Unstructured 也能处理但需 OCR 引擎 (Tesseract/PaddleOCR)
#               我们选择用 PaddleOCR 专门处理 (pdf_scanned.py)
#
# 【引用】被 pipelines/ingest/loaders.py 的 _load_electronic 调用
# ============================================================================

from __future__ import annotations

import logging
from pathlib import Path

from langchain_core.documents import Document

logger = logging.getLogger(__name__)


async def load_electronic_pdf(file_path: str) -> list[Document]:
    """用 Unstructured hi_res 加载电子 PDF

    【输出】每个 element → 一个 LangChain Document:
      - page_content: 元素文本
      - metadata: {source_path, file_type, pdf_type, element_type, page_number}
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
