# ============================================================================
# 模块: ingest/structure_analyzer.py — 文档结构分析器
# ============================================================================
# 【功能】解析文档的标题层级结构，构建 DocNode 树形结构。
#         支持中英文多种标题格式。
#
# 【原理】文档结构分析 (Document Structure Analysis):
#   1. 扫描每个段落，用正则匹配判断是否为标题
#   2. 根据标题层级 (level 1-3) 构建树 (用栈维护当前路径)
#   3. 非标题的普通段落归入当前最深节点的 paragraph 列表
#
# 【支持的标题格式】
#   - 中文传统: "第一章 xx", "第一节 xx"
#   - 序号: "1.1 xx", "一、xx", "(一) xx"
#   - Markdown: "# H1", "## H2", "### H3"
#   - 英文大写: "INTRODUCTION", "METHODS"
#
# 【栈式树构建算法】
#   用 stack 记录从根到当前节点的路径:
#     - 新标题 level > 栈顶 level → push 新节点
#     - 新标题 level ≤ 栈顶 level → pop 直到 stack[-1].level < level → push
#     - 普通段落 → 归入 stack[-1].paragraphs
#   这保证树的结构正确: 子标题不会挂错父节点。
#
# 【引用】被 pipelines/ingest/pipeline.py 的 Step 3 调用
#         被 chunker.py 用于按章节划分文档块
# ============================================================================

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from langchain_core.documents import Document

logger = logging.getLogger(__name__)

# ------------------------------------------------------------------
# 标题检测正则 (按优先级)
# ------------------------------------------------------------------
_HEADING_PATTERNS: list[tuple[re.Pattern[str], int]] = [
    # "第X章" / "第X节" / "第X篇"
    (re.compile(r"^第[一二三四五六七八九十百千\d]+[章节篇部]"), 1),
    # "X.Y" 序号 + 空格 + 文字 (西式标题)
    (re.compile(r"^\d+(\.\d+)*\s+\S"), 2),
    # Markdown 标题 (# ## ###)
    (re.compile(r"^#{1,6}\s+"), 0),  # level 由#的个数动态决定
    # "一、" / "(一)" / "1." 等中文序号
    (re.compile(r"^[（(]?[一二三四五六七八九十百千]+[）)]?\s*[、,，]"), 3),
    (re.compile(r"^[（(]?\d+[）)]?\s*[、,，.]"), 3),
    # 全大写的短行 (英文标题)
    (re.compile(r"^[A-Z][A-Z\s-]{3,}$"), 2),
]


def _detect_heading(text: str) -> int | None:
    """判断 text 是否是标题，返回 level (1-3) 或 None"""
    stripped = text.strip()
    if not stripped:
        return None

    # Markdown 标题特殊处理: #=1, ##=2, ###=3
    md_match = re.match(r"^(#{1,6})\s+", stripped)
    if md_match:
        level = len(md_match.group(1))
        return min(level, 3)

    for pattern, default_level in _HEADING_PATTERNS:
        if pattern.match(stripped):
            return default_level

    return None


# ------------------------------------------------------------------
# DocNode — 文档结构树的节点
# ------------------------------------------------------------------
@dataclass
class DocNode:
    """文档结构树的节点

    【树结构】title → children (子节点) → children... (多级嵌套)
      叶子节点有 paragraphs (实际文本)
      根节点 level=0 (无标题时的默认节点)
    """
    title: str                                   # 节点标题
    level: int = 0                               # 标题层级: 0=根, 1=H1, 2=H2, 3=H3
    children: list[DocNode] = field(default_factory=list)
    paragraphs: list[str] = field(default_factory=list)  # 该节点下的文本段落
    metadata: dict = field(default_factory=dict)

    def flatten(self) -> list[DocNode]:
        """深度优先遍历 (pre-order)，返回所有节点的扁平列表"""
        result = [self]
        for child in self.children:
            result.extend(child.flatten())
        return result

    def to_dict(self) -> dict:
        """序列化为普通 dict (调试/JSON 输出)"""
        return {
            "title": self.title, "level": self.level,
            "paragraphs": self.paragraphs, "metadata": self.metadata,
            "children": [c.to_dict() for c in self.children],
        }


# ------------------------------------------------------------------
# StructureAnalyzer
# ------------------------------------------------------------------
class StructureAnalyzer:
    """分析 LangChain Document 列表，构建文档结构树"""

    async def analyze(self, docs: list[Document], title: str = "") -> DocNode:
        """分析文档结构 → 返回根 DocNode

        【栈式构树】
          遍历所有段落:
            - 检测到标题 → pop 直到找到合适的父级 → 创建新节点 → push
            - 普通段落 → 归入 stack[-1].paragraphs
        """
        # 从所有 Document 中提取段落文本
        full_text_parts: list[str] = []
        for doc in docs:
            text = doc.page_content.strip()
            if text:
                full_text_parts.append(text)

        paragraphs: list[str] = []
        for part in full_text_parts:
            for line in part.splitlines():
                stripped = line.strip()
                if stripped:
                    paragraphs.append(stripped)

        if not paragraphs:
            return DocNode(title=title or "Untitled")

        doc_metadata = docs[0].metadata.copy() if docs else {}

        # 构建树 (栈式算法)
        root = DocNode(title=title or paragraphs[0], level=0, metadata=doc_metadata)
        stack: list[DocNode] = [root]

        for para in paragraphs:
            heading_level = _detect_heading(para)

            if heading_level is not None:
                # 找到合适的父级节点: pop 直到栈顶 level < 新标题 level
                while len(stack) > 1 and stack[-1].level >= heading_level:
                    stack.pop()

                node = DocNode(title=para, level=heading_level, metadata=doc_metadata)
                stack[-1].children.append(node)
                stack.append(node)
            else:
                # 普通段落 → 归入当前最深节点
                stack[-1].paragraphs.append(para)

        logger.info("StructureAnalyzer built tree with %d nodes", len(root.flatten()))
        return root
