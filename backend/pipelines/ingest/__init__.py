# ============================================================================
# 模块: pipelines/ingest/ — 文档入库流水线包
# ============================================================================
# 【功能】将文档 (PDF/TXT/MD/HTML) 经过 7 个阶段处理，最终写入 Elasticsearch。
#         这是知识库"构建"流水线的完整实现。
#
# 【流水线步骤】
#   源文件 → [Load] → [Clean] → [Structure] → [Chunk] → [Enrich] → [Embed] → [Index]
#   各阶段说明:
#     - Load (loaders.py):    根据文件类型选择加载器 (PDF/TXT/HTML/图片)
#     - Clean (cleaner.py):   去 HTML 标签、Unicode 正规化、删锅炉板
#     - Structure (structure_analyzer.py): 识别标题层级构建 DocNode 树
#     - Chunk (chunker.py):   段落优先的智能分块 + 重叠 + 块间链表
#     - Enrich (context_enricher.py): 注入文档级上下文 (Template/LLM 双策略)
#     - Embed (embedder.py):  文本 → 1024 维向量 (Qwen) → 写入 ES
#     - Index (embedder.py):  块 + 文档摘要 双索引写入
#
# 【导出组件 (__all__)】
#   - DocumentLoaderRouter:  文档加载器路由器 (策略模式)
#   - TextCleaner / strip_html: 文本清洗工具
#   - StructureAnalyzer / DocNode: 文档结构分析
#   - SmartChunker / Chunk: 智能文档分块
#   - ContextEnricher / TemplateContextEnricher / LLMContextEnricher: 上下文注入 (策略模式)
#   - EnricherRouter: 根据文档结构评分选择注入策略
#   - ESIndexWriter: ES 索引写入器
#   - run_ingest_pipeline: 流水线入口函数
#
# 【设计模式】
#   - Strategy Pattern: EnricherRouter 根据评分选择 Template 或 LLM 策略
#   - Factory Pattern:  DocumentLoaderRouter 根据文件类型创建对应的加载器
#   - Composite Pattern: DocNode 树形结构表示文档层级
#
# 【引用】
#   - 被 seed_data/seed_loader.py 调用 (预置种子数据入库)
#   - 被 pipelines/ingest/pipeline.py 编排所有组件
# ============================================================================

from backend.pipelines.ingest.loaders import DocumentLoaderRouter
from backend.pipelines.ingest.cleaner import TextCleaner, strip_html
from backend.pipelines.ingest.structure_analyzer import StructureAnalyzer, DocNode
from backend.pipelines.ingest.chunker import SmartChunker, Chunk
from backend.pipelines.ingest.context_enricher import (
    ContextEnricher,
    TemplateContextEnricher,
    LLMContextEnricher,
    EnricherRouter,
)
from backend.pipelines.ingest.embedder import ESIndexWriter
from backend.pipelines.ingest.pipeline import run_ingest_pipeline

__all__ = [
    "DocumentLoaderRouter",
    "TextCleaner",
    "strip_html",
    "StructureAnalyzer",
    "DocNode",
    "SmartChunker",
    "Chunk",
    "ContextEnricher",
    "TemplateContextEnricher",
    "LLMContextEnricher",
    "EnricherRouter",
    "ESIndexWriter",
    "run_ingest_pipeline",
]
