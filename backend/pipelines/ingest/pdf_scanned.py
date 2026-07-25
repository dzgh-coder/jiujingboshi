# ============================================================================
# 模块: ingest/pdf_scanned.py — 扫描版 PDF 加载 (PaddleOCR)
# ============================================================================
# 【功能】将扫描版 (纯图片) PDF 转为图像，用 PaddleOCR 提取文字。
#         适用于不支持文字提取的旧资料/图书扫描件/档案照片。
#
# 【原理】
# 1. pdf2image: 将 PDF 每页转为 300 DPI 的 PNG 图像
#    (300 DPI 是 OCR 的推荐分辨率: 太低识别不准，太高计算量大)
# 2. PaddleOCR: 百度开源的 OCR 引擎
#    - use_angle_cls=True: 自动旋转纠正 (倾斜文本)
#    - lang="ch": 中英文混合识别
#    - 输出: [[[bbox], [text, confidence]], ...]
# 3. 逐页识别 → 拼接文本 → 创建 Document
#
# 【延迟导入】PaddleOCR 体积大且非核心依赖，只有遇到扫描 PDF 时才导入。
#
# 【引用】被 pipelines/ingest/loaders.py 的 _load_scanned 调用
# ============================================================================

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from langchain_core.documents import Document

logger = logging.getLogger(__name__)


async def load_scanned_pdf(file_path: str) -> list[Document]:
    """扫描版 PDF → 300 DPI 图像 → PaddleOCR → LangChain Documents

    【步骤】
      1. pdf2image 将每页转为图像
      2. 初始化 PaddleOCR (中文 + 角度分类)
      3. 每页临时保存 PNG → ocr.ocr() → 提取文本行
      4. 清理临时文件
      5. 返回每页一个 Document 的列表
    """
    # 延迟导入 — 只有遇到扫描 PDF 时才需要这两个库
    try:
        from pdf2image import convert_from_path
    except ImportError:
        raise ImportError("pdf2image is required to process scanned PDFs. Install with: pip install pdf2image")

    try:
        from paddleocr import PaddleOCR
    except ImportError:
        raise ImportError("PaddleOCR is required to process scanned PDFs. Install with: pip install paddleocr")

    logger.info("Loading scanned PDF with PaddleOCR: %s", file_path)

    # Step 1: PDF → 图像 (300 DPI)
    images = convert_from_path(file_path, dpi=300)
    logger.info("Converted %d pages to images", len(images))

    # Step 2: 初始化 PaddleOCR (一次)
    ocr = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)

    # Step 3: 逐页 OCR
    documents: list[Document] = []
    for page_num, image in enumerate(images, start=1):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            image.save(tmp.name, "PNG")
            tmp_path = tmp.name

        try:
            result = ocr.ocr(tmp_path, cls=True)
        finally:
            Path(tmp_path).unlink(missing_ok=True)  # 清理临时文件

        # result 格式: [[[[x1,y1],...,[x4,y4]], [text, confidence]], ...]
        lines: list[str] = []
        if result and result[0]:
            for line in result[0]:
                text = line[1][0] if len(line) > 1 else ""
                if text.strip():
                    lines.append(text.strip())

        page_text = "\n".join(lines)
        documents.append(Document(
            page_content=page_text,
            metadata={
                "source_path": file_path, "file_type": "pdf",
                "pdf_type": "scanned", "page_number": page_num,
            },
        ))

    logger.info("PaddleOCR extracted text from %d pages", len(documents))
    return documents
