# ============================================================================
# 模块: ingest/chunker.py — 智能文档分块器
# ============================================================================
# 【功能】将文档按段落边界+语义断点切分为长度均匀的重叠块。
#         保留块之间的前后链接，用于检索时的上下文扩展。
#
# 【原理】
# 1. 段落优先 (Paragraph-Preserving Chunking):
#    优先在段落边界分割。段落是自然语义单元，切断段落会破坏上下文。
#    仅当单个段落过长时才在句末标点处分割。
#
# 2. 重叠 (Overlap):
#    相邻块之间有 chunk_overlap 个 token 的重叠。
#    防止关键信息恰好处于两块之间的边界 (如在 "茅台产于" 和 "贵州" 之间切断)。
#    重叠内容: 取上一块最后 N 个字符作为下一块的开头。
#
# 3. 块间链 (Prev/Next Chunk Linking):
#    每个 chunk 记录 prev_chunk_id 和 next_chunk_id。
#    检索命中时可通过链表拉取上下文块，扩展检索的上下文窗口。
#    这是一种"轻量级上下文扩展"，比滑动窗口更精确。
#
# 4. Token 近似计数:
#    中文 1 字符 ≈ 1.5 tokens (保守估计)。
#    chunk_size=800 对应 char_limit = 800 × 1.5 = 1200 字符。
#
# 【数据类】Chunk: 智能分块的结果单元
#
# 【引用】被 pipelines/ingest/pipeline.py 的 Step 4 调用
# ============================================================================

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from uuid import uuid4

from backend.pipelines.ingest.structure_analyzer import DocNode

logger = logging.getLogger(__name__)

_SENTENCE_ENDS = re.compile(r"[。！？.!?\n]")  # 中英文句末标点
_CHARS_PER_TOKEN = 1.5  # 中文保守估算: 1 token ≈ 1.5 字符


@dataclass
class Chunk:
    """智能分块结果

    Attributes:
        text: 块文本内容
        start_idx/end_idx: 在原始文档中的字符偏移
        section_path: 章节路径 (如 "第一章 > 酿造工艺")
        prev_chunk_id/next_chunk_id: 前后块链接 (None 表示首/尾块)
    """
    text: str
    start_idx: int
    end_idx: int
    section_path: str
    prev_chunk_id: str | None
    next_chunk_id: str | None


class SmartChunker:
    """按段落边界 + 语义断点分块，保留块间链接

    Parameters:
        chunk_size: 目标块大小 (tokens 数)
        chunk_overlap: 相邻块重叠大小 (tokens 数)
    """

    def __init__(self, chunk_size: int = 800, chunk_overlap: int = 100) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._chunk_chars = int(chunk_size * _CHARS_PER_TOKEN)     # ~1200 字符
        self._overlap_chars = int(chunk_overlap * _CHARS_PER_TOKEN) # ~150 字符

    async def chunk(self, doc_tree: DocNode, full_text: str) -> list[Chunk]:
        """将文档拆分为 Chunk 序列

        【算法】
          1. 从 DocNode 树深度优先收集 (section_path, paragraph) 对
          2. 逐段累加:
             - 未超限 → 继续累加
             - 超限且已有内容 → 封口当前块，加 overlap 头，开始新块
             - 超限且超 20% (单个大段) → 在句末分割
          3. 遍历完所有段落 → 封口最后一块
          4. 建立块间链 (prev/next_chunk_id)
        """
        # 1. 收集段落
        paragraphs_with_paths = self._collect_paragraphs(doc_tree)
        if not paragraphs_with_paths:
            logger.warning("No paragraphs to chunk")
            return []

        # 2. 逐段累加分块
        chunks: list[Chunk] = []
        current_text = ""
        current_start_idx = 0
        current_section_path = ""

        for section_path, para in paragraphs_with_paths:
            if current_text and self._char_count(current_text + para) > self._chunk_chars and self._char_count(current_text) > self._chunk_chars * 0.3:
                chunk = self._make_chunk(current_text, current_start_idx, current_section_path)
                chunks.append(chunk)

                overlap_text = self._tail_chars(current_text, self._overlap_chars)
                current_text = overlap_text + para
                current_start_idx = current_start_idx + max(0, len(chunks[-1].text) - len(overlap_text))
                current_section_path = section_path
                continue

            if not current_text:
                current_start_idx = self._find_offset(full_text, para, current_start_idx)
                current_section_path = section_path
                current_text = para
            else:
                current_text += "\n" + para
                if not current_section_path:
                    current_section_path = section_path

            # 超大段落 → 在句末强制分割
            while self._char_count(current_text) > self._chunk_chars * 1.2:
                split_point = self._find_split_point(current_text)
                chunk_text = current_text[:split_point].strip()
                if chunk_text:
                    chunk = self._make_chunk(chunk_text, current_start_idx, current_section_path)
                    chunks.append(chunk)
                current_text = current_text[split_point:].strip()
                current_start_idx = current_start_idx + split_point

        # 3. 封口最后一块
        if current_text.strip():
            chunk = self._make_chunk(current_text, current_start_idx, current_section_path)
            chunks.append(chunk)

        # 4. 建立块间链
        for i in range(len(chunks)):
            if i > 0:
                chunks[i].prev_chunk_id = chunks[i - 1]._id
            if i < len(chunks) - 1:
                chunks[i].next_chunk_id = chunks[i + 1]._id

        logger.info("SmartChunker produced %d chunks", len(chunks))
        return chunks

    def _collect_paragraphs(self, node: DocNode, path_prefix: str = "") -> list[tuple[str, str]]:
        """深度优先收集 (section_path, paragraph) 对"""
        result: list[tuple[str, str]] = []
        current_path = f"{path_prefix} > {node.title}" if path_prefix else node.title
        for para in node.paragraphs:
            result.append((current_path, para))
        for child in node.children:
            result.extend(self._collect_paragraphs(child, current_path))
        return result

    def _make_chunk(self, text: str, start_idx: int, section_path: str) -> Chunk:
        chunk = Chunk(
            text=text.strip(), start_idx=start_idx,
            end_idx=start_idx + len(text), section_path=section_path,
            prev_chunk_id=None, next_chunk_id=None,
        )
        chunk._id = uuid4().hex  # 临时 ID，用于建立块间链表
        return chunk

    def _find_offset(self, full_text: str, needle: str, start_hint: int) -> int:
        """在全文查找 needle 的字符偏移"""
        idx = full_text.find(needle, start_hint)
        if idx == -1:
            idx = full_text.find(needle)
        return idx if idx != -1 else start_hint

    def _find_split_point(self, text: str) -> int:
        """在 chunk_chars 范围内找最近的句末点"""
        limit = self._chunk_chars
        for m in _SENTENCE_ENDS.finditer(text):
            pos = m.end()
            if pos >= limit:
                return pos
        return min(limit, len(text))

    @staticmethod
    def _char_count(text: str) -> int:
        return len(text)

    @staticmethod
    def _tail_chars(text: str, n: int) -> str:
        """取 text 的最后 n 个字符"""
        return text[-n:] if len(text) > n else text
