# ============================================================================
# 模块: query/context_assembler.py — 上下文组装 (去重/截断/标注)
# ============================================================================
# 【功能】将检索+重排后的 chunk 列表组装为一个送给 LLM 的参考文档字符串。
#         核心操作: 去重 → 排序 → 截断 (控制 token 数) → 加来源标注
#
# 【原理】
# 1. 去重 (Deduplication):
#    同一文档同一章节可能被检索到多个 chunk (如段落开头和结尾)。
#    只保留得分最高的那一个，避免上下文中的重复信息。
#
# 2. 截断 (Truncation):
#    LLM 有上下文长度限制 (context window)。
#    本系统设置 context_max_tokens=4000 (约 8000 中文字)。
#    用字符数/token≈2 的近似公式估算 (1 中文字 ≈ 2 tokens)。
#
# 3. 来源标注 (Source Labeling):
#    每个 chunk 前添加结构化的来源标签:
#    [1] 文档: 茅台酿造工艺 | 章节: 制曲 | 类型: 白酒 | 分类: 酿造
#    这帮助 LLM 区分不同来源并在回答中准确引用。
#
# 【引用】被 pipelines/query/pipeline.py 的 Step 5 调用
# ============================================================================

from backend.core.config import get_settings

settings = get_settings()


class ContextAssembler:
    """组装检索到的 chunk 为 LLM 上下文字符串"""

    def __init__(self, max_tokens: int | None = None):
        self.max_tokens = max_tokens or settings.context_max_tokens
        """上下文最大 token 数 — 默认 4000，确保不超出 DeepSeek 限制"""

    def assemble(self, chunks: list[dict]) -> str:
        """构建 LLM 上下文字符串

        【流程】
          1. 按 score 降序排列 → 得分最高的 chunk 优先保留
          2. 对 (document_id, section_path) 去重 → 同节只保留一个
          3. 逐个添加 [标签+文本] block，估算 token 数
          4. 超出 max_tokens 时截断最后一个 block
          5. 返回拼接好的 context 字符串

        参数:
            chunks: [{"chunk_text": "...", "metadata": {...}, "score": 0.95}, ...]

        返回:
            格式化的参考文档字符串
        """
        if not chunks:
            return ""

        # ---- Step 1: 去重 (按 (document_id, section_path)) ----
        seen: set[tuple[str, str]] = set()
        deduped: list[dict] = []
        sorted_chunks = sorted(chunks, key=lambda c: c.get("score", 0.0), reverse=True)
        for chunk in sorted_chunks:
            meta = chunk.get("metadata", {})
            doc_id = meta.get("document_id", "")
            section = meta.get("section_path", "")
            key = (str(doc_id), str(section))
            if key not in seen:
                seen.add(key)
                deduped.append(chunk)

        # ---- Step 2: 组装 + 截断 ----
        parts: list[str] = []
        token_estimate = 0
        chars_per_token = 2  # 近似: 1 token ≈ 2 中文字符

        for i, chunk in enumerate(deduped):
            meta = chunk.get("metadata", {})
            chunk_text = chunk.get("chunk_text", "")

            # 构建带来源标签的文本块
            source_label = self._build_source_label(i + 1, meta)
            block = f"{source_label}\n{chunk_text}\n"

            block_tokens = len(block) / chars_per_token

            if token_estimate + block_tokens > self.max_tokens:
                # 当前块放不下 → 截断后停止
                remaining_tokens = self.max_tokens - token_estimate
                remaining_chars = int(remaining_tokens * chars_per_token)
                if remaining_chars > len(source_label) + 20:
                    truncated_text = block[:remaining_chars] + "..."
                    parts.append(truncated_text)
                break

            parts.append(block)
            token_estimate += block_tokens

        return "\n".join(parts).strip()

    @staticmethod
    def _build_source_label(index: int, metadata: dict) -> str:
        """构建来源标签 — 格式化为 LLM 友好的结构化前缀

        示例输出:
          [1] 文档: 茅台酿造工艺 | 章节: 制曲流程 | 类型: 白酒 | 分类: 酿造
        """
        doc_title = metadata.get("title", metadata.get("document_title", "未知文档"))
        section = metadata.get("section_path", "")
        alcohol_type = metadata.get("alcohol_type", "")
        category = metadata.get("category", "")

        label = f"[{index}] 文档: {doc_title}"
        if section:
            label += f" | 章节: {section}"
        if alcohol_type:
            label += f" | 类型: {alcohol_type}"
        if category:
            label += f" | 分类: {category}"
        return label
