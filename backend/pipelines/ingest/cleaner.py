# ============================================================================
# 模块: ingest/cleaner.py — 文本清洗器
# ============================================================================
# 【功能】标准化文档文本: 去HTML标签 / Unicode正规化 / 去锅炉板 / 统一空白。
#
# 【原理】
# 1. HTML 剥离: 使用 Python 内置 HTMLParser (不依赖 BeautifulSoup)
#    将 HTML 标签去除，保留文本内容。
#    <div>茅台是中国名酒</div> → "茅台是中国名酒"
#
# 2. Unicode 正规化 (NFKC):
#    NFKC = Normalization Form KC (Compatibility + Composition)
#    将"兼容字符"转为标准形式: 全角数字→半角，合字→分解，
#    商标符号简化等。确保后续分词和 embedding 的一致性。
#
# 3. 锅炉板 (Boilerplate) 检测:
#    页眉页脚、页码、版权声明等在正文中无意义。
#    正则匹配并删除: "第 X 页", "Page N", "版权所有", "翻版必究", 横线分隔符
#
# 4. 空白规范化:
#    - 连续空格 → 单个空格
#    - ≥3 个连续换行 → 2 个换行 (保留段落分隔但消除过度空白)
#
# 【引用】被 pipelines/ingest/pipeline.py 的 Step 2 调用
# ============================================================================

from __future__ import annotations

import re
import unicodedata
from html.parser import HTMLParser


class _MLStripper(HTMLParser):
    """HTML 标签剥离器 — 继承标准库 HTMLParser

    【原理】HTMLParser 是事件驱动的 SAX 风格解析器:
      - 遇到标签 → 自动调用 handle_starttag/handle_endtag (这里忽略)
      - 遇到文本 → handle_data() → 收集到 _parts
      - 解析完成后 text 属性返回纯文本
    """
    def __init__(self) -> None:
        super().__init__()
        self.reset()
        self._parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    @property
    def text(self) -> str:
        return "".join(self._parts)


def strip_html(raw: str) -> str:
    """去除 HTML 标签，返回纯文本"""
    stripper = _MLStripper()
    stripper.feed(raw)
    return stripper.text


# ------------------------------------------------------------------
# 锅炉板正则 — 匹配页眉页脚、页码、版权声明等
# ------------------------------------------------------------------
BOILERPLATE_PATTERNS = [
    re.compile(r"^\d+$"),                          # 纯数字 (页码)
    re.compile(r"^\d+\s*/\s*\d+$"),                # "1/10"
    re.compile(r"^第\s*\d+\s*页$"),                 # "第 1 页"
    re.compile(r"^Page\s+\d+$", re.IGNORECASE),    # "Page 1"
    re.compile(r"^[─═━]{5,}$"),                    # 横线分隔符
    re.compile(r"^未经授权.*$"),                     # 版权声明
    re.compile(r"^版权所有.*$"),
    re.compile(r"^翻印必究.*$"),
]


class TextCleaner:
    """文档文本标准化器"""

    async def clean(self, text: str, strip_html_tags: bool = True) -> str:
        """清理文本: 去 HTML → Unicode 正规化 → 空白统一 → 去锅炉板

        【步骤】
          1. HTML 剥离 (可选)
          2. Unicode NFKC 正规化 (统一全半角、简繁体等)
          3. 水平空白 → 单个空格
          4. 3+ 连续换行 → 2 个换行
          5. 逐行匹配锅炉板正则 → 删除匹配行
          6. 首尾去空白
        """
        if strip_html_tags:
            text = strip_html(text)

        # NFKC: Compatibility Decomposition + Canonical Composition
        text = unicodedata.normalize("NFKC", text)

        # 空白规范化
        text = re.sub(r"[^\S\n]+", " ", text)    # 水平空白 → 单空格
        text = re.sub(r"\n{3,}", "\n\n", text)   # 3+ 换行 → 2 换行

        # 逐行匹配锅炉板
        lines = text.splitlines()
        cleaned_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                cleaned_lines.append("")
                continue
            if any(pat.match(stripped) for pat in BOILERPLATE_PATTERNS):
                continue
            cleaned_lines.append(stripped)

        text = "\n".join(cleaned_lines)
        return text.strip()

    async def clean_documents(self, docs: list[Document]) -> list[Document]:
        """批量清洗 Document 列表 — 修改 page_content 后返回"""
        from langchain_core.documents import Document  # 延迟导入以隔离测试

        for doc in docs:
            doc.page_content = await self.clean(doc.page_content)
        return docs
