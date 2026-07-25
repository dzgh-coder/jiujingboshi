# ============================================================================
# 模块: ingest/loaders.py — 文档加载器路由器
# ============================================================================
# 【功能】根据文件扩展名路由到对应的加载器。支持 4 种文件类型:
#   - PDF → 自动检测电子/扫描版 → pdf_electronic.pdf_scanned
#   - TXT/MD → TextLoader (UTF-8)
#   - HTML → WebBaseLoader
#   - 图片 → 占位 Document (实际处理在 vision pipeline)
#
# 【原理】Strategy Pattern (策略模式):
#   DocumentLoaderRouter 是"路由器"，根据文件类型选择具体加载策略。
#   _detect_pdf_type 是"启发式分类器"，通过 pypdf 读取字符密度判断
#   是电子 PDF (有文字层) 还是扫描版 PDF (纯图片，需 OCR)。
#
# 【PDF 检测逻辑】
#   pypdf.PdfReader.extract_text() 逐页提取文字:
#     avg_chars/page < 100 → 扫描版 (文字太少，是图片PDF)
#     avg_chars/page ≥ 100 → 电子版 (有足够的文字层)
#   这是一个启发式规则，边缘情况可能误判 (如全是图片的电子PDF)。
#
# 【引用】被 pipelines/ingest/pipeline.py 的 Step 1 调用
# ============================================================================

from __future__ import annotations

import logging
from pathlib import Path

from langchain_core.documents import Document

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# MIME / 扩展名映射
# ------------------------------------------------------------------
PDF_EXTENSIONS = {".pdf"}
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".rst"}
HTML_EXTENSIONS = {".html", ".htm"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}

ALL_SUPPORTED_EXTENSIONS = PDF_EXTENSIONS | TEXT_EXTENSIONS | HTML_EXTENSIONS | IMAGE_EXTENSIONS


def _guess_file_type(file_path: str | Path) -> str:
    """从扩展名推断文件类型"""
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


# ------------------------------------------------------------------
# PDF 类型检测 (电子版 vs 扫描版)
# ------------------------------------------------------------------

async def _detect_pdf_type(file_path: str) -> str:
    """通过 pypdf 检测 PDF 类型

    启发式规则: 平均每页字符数 < 100 → 扫描版 (需 OCR), 否则为电子版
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


# ------------------------------------------------------------------
# 加载器路由器
# ------------------------------------------------------------------

class DocumentLoaderRouter:
    """根据文件类型路由到对应的 LangChain 加载器"""

    async def load(self, file_path: str, file_type: str | None = None) -> list[Document]:
        """加载文件 → 返回 LangChain Document 列表

        PDF 先检测电子/扫描版，再选择对应加载器（延迟导入确保依赖存在性）。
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
            return _load_image_placeholder(file_path)  # 视觉流水线单独处理图片

        raise ValueError(f"Unsupported file type: {file_type}")


# ------------------------------------------------------------------
# 各类型加载器 (委托给专门的模块)
# ------------------------------------------------------------------

async def _load_electronic(file_path: str) -> list[Document]:
    """电子版 PDF — Unstructured hi_res 解析 (含layout_detection)"""
    from backend.pipelines.ingest.pdf_electronic import load_electronic_pdf
    return await load_electronic_pdf(file_path)


async def _load_scanned(file_path: str) -> list[Document]:
    """扫描版 PDF — pdf2image + PaddleOCR"""
    from backend.pipelines.ingest.pdf_scanned import load_scanned_pdf
    return await load_scanned_pdf(file_path)


async def _load_text(file_path: str) -> list[Document]:
    """TXT/MD — LangChain TextLoader (自动检测编码)"""
    from langchain_community.document_loaders import TextLoader
    loader = TextLoader(file_path, autodetect_encoding=True)
    docs = loader.load()
    for doc in docs:
        doc.metadata.setdefault("source_path", file_path)
        doc.metadata.setdefault("file_type", "text")
    return docs


async def _load_html(file_path: str) -> list[Document]:
    """HTML — WebBaseLoader (支持本地 file:// 和远程 URL)"""
    from langchain_community.document_loaders import WebBaseLoader
    uri = file_path if "://" in file_path else f"file:///{file_path.replace(chr(92), '/')}"
    loader = WebBaseLoader(uri)
    docs = loader.load()
    for doc in docs:
        doc.metadata.setdefault("source_path", file_path)
        doc.metadata.setdefault("file_type", "html")
    return docs


def _load_image_placeholder(file_path: str) -> list[Document]:
    """图片的占位 Document — 视觉识别走单独的 vision pipeline"""
    logger.info("Image %r — returning placeholder (vision pipeline handles separately)", file_path)
    return [
        Document(
            page_content="",
            metadata={
                "source_path": file_path, "file_type": "image",
                "placeholder": True,
            },
        )
    ]
