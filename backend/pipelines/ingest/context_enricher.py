# ============================================================================
# 模块: ingest/context_enricher.py — 上下文注入 (Template/LLM双策略)
# ============================================================================
# 【功能】为每个文本块注入文档级别的上下文信息 (文档标题/作者/章节等)。
#         解决"孤立的 chunk 没有上下文可理解"的问题。
#
# 【原理】RAG 的核心挑战之一是"分块导致的上下文丢失"。
#   原始文档: [标题 茅台] [作者 张三] [正文 茅台产于贵州...]
#   分块后:   只有 "茅台产于贵州..." (丢失了标题和作者)
#   上下文注入就是在 chunk 前加上结构化的"你是谁"标签。
#
# 【双策略架构】
#   1. TemplateContextEnricher (默认策略):
#      用规则模板注入结构化信息。
#      优点: 快 (无 LLM 调用)、便宜、稳定
#      缺点: 格式固定，对低质量文档效果有限
#
#   2. LLMContextEnricher (备用策略):
#      用 LLM 生成自然语言上下文前缀。
#      优点: 灵活、对无结构文档也能产出好的上下文
#      缺点: 慢 (LLM 调用)、有成本
#
#   EnricherRouter 通过评分 (0-100) 选择策略:
#     评分 = 标题清晰度 (40%) + 段落边界 (35%) + 元数据丰富度 (25%)
#     评分 ≥ threshold (70) → Template → 评分 < threshold → LLM
#
# 【引用】被 pipelines/ingest/pipeline.py 的 Step 5 调用
# ============================================================================

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from backend.core.config import get_settings
from backend.pipelines.ingest.chunker import Chunk
from backend.pipelines.ingest.structure_analyzer import DocNode

logger = logging.getLogger(__name__)
settings = get_settings()


# ======================================================================
# 抽象基类
# ======================================================================
class ContextEnricher(ABC):
    """上下文注入策略的抽象基类 (Strategy Pattern)"""
    @abstractmethod
    async def enrich(
        self, chunk: Chunk, doc_tree: DocNode, doc_metadata: dict
    ) -> str:
        """返回注入上下文后的 enriched chunk text"""
        ...


# ======================================================================
# 策略 A: 模板注入 (快 + 免费 + 稳定)
# ======================================================================
class TemplateContextEnricher(ContextEnricher):
    """用固定模板注入文档级上下文

    【输出格式】
      [文档] 茅台酿造工艺 | 作者: 张三 | 出版: 2024
      [章节] 第一章 > 酿造工艺 > 制曲
      [类别] 白酒 > 酿造
      [上文衔接] [链接到前一文本块]
      [内容] {原始chunk文本}
    """

    async def enrich(self, chunk: Chunk, doc_tree: DocNode, doc_metadata: dict) -> str:
        parts: list[str] = []

        # [文档] 行
        doc_title = doc_metadata.get("title") or doc_tree.title or "未知文档"
        author = doc_metadata.get("author", "")
        year = doc_metadata.get("year", "")
        doc_line = f"[文档] {doc_title}"
        extras = []
        if author: extras.append(f"作者: {author}")
        if year: extras.append(f"出版: {year}")
        if extras: doc_line += " | " + " | ".join(extras)
        parts.append(doc_line)

        # [章节] 行
        if chunk.section_path:
            parts.append(f"[章节] {chunk.section_path}")

        # [类别] 行
        alcohol_type = doc_metadata.get("alcohol_type", "")
        category = doc_metadata.get("category", "")
        if alcohol_type or category:
            cat_line = "[类别]"
            if alcohol_type: cat_line += f" {alcohol_type}"
            if category: cat_line += f" > {category}"
            parts.append(cat_line.strip())

        # [上文衔接] 行
        if chunk.prev_chunk_id is not None:
            parts.append("[上文衔接] [链接到前一文本块]")

        # [内容] 行
        parts.append(f"[内容] {chunk.text}")

        return "\n".join(parts)


# ======================================================================
# 策略 B: LLM 注入 (慢但有创造力，用于低质量文档)
# ======================================================================
class LLMContextEnricher(ContextEnricher):
    """用 LLM 生成自然语言上下文前缀

    【场景】文档结构评分 < 70 时使用。低质量文档可能:
      - 无标题层级 (无结构)
      - 段落混乱 (无边界)
      - 元数据缺失 (无标签)
      此时固定的模板可能不奏效，需要 LLM 理解内容后生成上下文。
    """

    SYSTEM_PROMPT = (
        "你是酒经博士的文档上下文生成助手。"
        "请根据提供的文档结构信息和文本块内容，生成一个简洁的上下文前缀（2-3句话），"
        "说明本文档是什么、当前章节在文档中的位置、以及这段文本的主题。"
    )

    async def enrich(self, chunk: Chunk, doc_tree: DocNode, doc_metadata: dict) -> str:
        from langchain_deepseek import ChatDeepSeek
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = ChatDeepSeek(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.0,
        )

        doc_title = doc_metadata.get("title") or doc_tree.title or "未知文档"
        section = chunk.section_path or "未知章节"
        cat_info = f"{doc_metadata.get('alcohol_type', '')} > {doc_metadata.get('category', '')}"

        user_text = (
            f"文档标题: {doc_title}\n"
            f"类别: {cat_info}\n"
            f"章节路径: {section}\n"
            f"文档作者: {doc_metadata.get('author', '未知')}\n"
            f"出版年份: {doc_metadata.get('year', '未知')}\n\n"
            f"文本块内容:\n{chunk.text[:500]}\n\n"
            "请生成一个简洁的上下文前缀（2-3句话中文）。"
        )

        messages = [SystemMessage(content=self.SYSTEM_PROMPT), HumanMessage(content=user_text)]
        response = await llm.ainvoke(messages)
        prefix = response.content.strip()

        return f"[上下文]\n{prefix}\n\n{chunk.text}"


# ======================================================================
# 路由器: 计算文档结构评分 → 选择注入策略
# ======================================================================
class EnricherRouter:
    """根据文档结构评分选择上下文注入策略

    【评分维度】(总分 0-100)
      - Heading clarity (40%): 标题数量 + 最大深度
      - Paragraph boundaries (35%): 段落数 ≥5 → 满分
      - Metadata richness (25%): 6 个元数据字段的填充率
    """

    def __init__(self, threshold: float | None = None) -> None:
        self.threshold = threshold if threshold is not None else settings.context_enricher_threshold

    def evaluate(self, doc_tree: DocNode, doc_metadata: dict) -> float:
        """计算 0-100 的文档结构质量分数"""
        all_nodes = doc_tree.flatten()

        # Heading clarity (0-40)
        heading_nodes = [n for n in all_nodes if n.level > 0]
        if heading_nodes:
            max_depth = max(n.level for n in heading_nodes)
            heading_score = 40.0 * min(max_depth / 3.0, 1.0)
        else:
            heading_score = 0.0

        # Paragraph boundaries (0-35)
        total_paras = sum(len(n.paragraphs) for n in all_nodes)
        if total_paras >= 5:
            para_score = 35.0
        elif total_paras >= 2:
            para_score = 35.0 * (total_paras / 5.0)
        else:
            para_score = 0.0

        # Metadata richness (0-25)
        meta_fields = 0
        for key in ("title", "author", "year", "alcohol_type", "category", "keywords"):
            if doc_metadata.get(key):
                meta_fields += 1
        meta_score = 25.0 * (meta_fields / 6.0)

        total = heading_score + para_score + meta_score
        logger.debug("EnricherRouter score=%.1f (heading=%.1f, para=%.1f, meta=%.1f)",
                     total, heading_score, para_score, meta_score)
        return total

    def select(self, score: float) -> ContextEnricher:
        """选择注入策略 — ≥threshold 用 Template, <threshold 用 LLM"""
        if score >= self.threshold:
            logger.info("Score %.1f >= threshold %.1f → TemplateContextEnricher", score, self.threshold)
            return TemplateContextEnricher()
        logger.info("Score %.1f < threshold %.1f → LLMContextEnricher", score, self.threshold)
        return LLMContextEnricher()
