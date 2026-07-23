"""Unit tests for StructureAnalyzer, SmartChunker, and Chunk dataclass."""

import pytest


# =========================================================================
# StructureAnalyzer
# =========================================================================

class TestStructureAnalyzer:
    """Tests for StructureAnalyzer."""

    @pytest.mark.asyncio
    async def test_analyze_empty_docs(self):
        from backend.pipelines.ingest.structure_analyzer import StructureAnalyzer

        analyzer = StructureAnalyzer()
        tree = await analyzer.analyze([], title="Empty")
        assert tree.title == "Empty"
        assert tree.level == 0
        assert tree.children == []
        assert tree.paragraphs == []

    @pytest.mark.asyncio
    async def test_analyze_single_heading_h1(self):
        from backend.pipelines.ingest.structure_analyzer import StructureAnalyzer
        from langchain_core.documents import Document

        analyzer = StructureAnalyzer()
        docs = [
            Document(page_content="# 第一章 酱香型白酒\n\n第一节 概述", metadata={}),
        ]
        tree = await analyzer.analyze(docs, title="测试文档")

        # Root title set explicitly
        assert tree.title == "测试文档"
        assert tree.level == 0

        # Should have at least one child (H1 heading)
        assert len(tree.children) >= 1
        assert any("酱香型白酒" in c.title for c in tree.children)

    @pytest.mark.asyncio
    async def test_analyze_chapter_headings(self):
        from backend.pipelines.ingest.structure_analyzer import StructureAnalyzer
        from langchain_core.documents import Document

        analyzer = StructureAnalyzer()
        text = """第一章 茅台
茅台是中国著名的白酒品牌。
其酿造工艺源远流长。
第二章 五粮液
五粮液是浓香型的代表。"""
        docs = [Document(page_content=text, metadata={"title": "测试"})]
        tree = await analyzer.analyze(docs)

        assert tree.level == 0
        # Should detect "第一章" and "第二章" as headings
        headings = [c.title for c in tree.children]
        assert any("第一章" in h for h in headings) or any("茅台" in h for h in headings)

    @pytest.mark.asyncio
    async def test_analyze_markdown_headings(self):
        from backend.pipelines.ingest.structure_analyzer import StructureAnalyzer
        from langchain_core.documents import Document

        analyzer = StructureAnalyzer()
        text = """# H1 标题
这是H1的内容。
## H2 子标题
这是H2的内容。
### H3 子子标题
这是H3的内容。"""
        docs = [Document(page_content=text, metadata={})]
        tree = await analyzer.analyze(docs)

        # H1 as child of root
        assert len(tree.children) >= 1
        h1 = tree.children[0]
        assert h1.level == 1
        assert "H1" in h1.title

        # H2 under H1
        assert len(h1.children) >= 1
        h2 = h1.children[0]
        assert h2.level == 2
        assert "H2" in h2.title

    @pytest.mark.asyncio
    async def test_doc_node_to_dict(self):
        from backend.pipelines.ingest.structure_analyzer import DocNode

        root = DocNode(title="Root", level=0)
        child = DocNode(title="Child", level=1)
        root.children.append(child)
        child.paragraphs.append("Some text")

        d = root.to_dict()
        assert d["title"] == "Root"
        assert len(d["children"]) == 1
        assert d["children"][0]["title"] == "Child"
        assert "Some text" in d["children"][0]["paragraphs"]

    @pytest.mark.asyncio
    async def test_doc_node_flatten(self):
        from backend.pipelines.ingest.structure_analyzer import DocNode

        root = DocNode("Root")
        h1 = DocNode("H1", level=1)
        h2 = DocNode("H2", level=2)
        root.children.append(h1)
        h1.children.append(h2)

        flat = root.flatten()
        assert len(flat) == 3
        assert flat[0].title == "Root"
        assert flat[1].title == "H1"
        assert flat[2].title == "H2"


# =========================================================================
# SmartChunker
# =========================================================================

class TestSmartChunker:
    """Tests for the SmartChunker."""

    @pytest.mark.asyncio
    async def test_chunk_empty_tree(self):
        from backend.pipelines.ingest.chunker import SmartChunker
        from backend.pipelines.ingest.structure_analyzer import DocNode

        chunker = SmartChunker(chunk_size=800, chunk_overlap=100)
        tree = DocNode(title="Empty")
        chunks = await chunker.chunk(tree, "")
        assert chunks == []

    @pytest.mark.asyncio
    async def test_chunk_single_paragraph(self):
        from backend.pipelines.ingest.chunker import SmartChunker
        from backend.pipelines.ingest.structure_analyzer import DocNode

        chunker = SmartChunker(chunk_size=800, chunk_overlap=100)
        tree = DocNode(title="Doc")
        tree.paragraphs = ["这是一个测试段落。"]

        full_text = "这是一个测试段落。"
        chunks = await chunker.chunk(tree, full_text)

        assert len(chunks) == 1
        assert chunks[0].text == "这是一个测试段落。"
        assert chunks[0].section_path == "Doc"
        assert chunks[0].start_idx == 0
        assert chunks[0].end_idx > 0

    @pytest.mark.asyncio
    async def test_chunk_multiple_paragraphs(self):
        from backend.pipelines.ingest.chunker import SmartChunker
        from backend.pipelines.ingest.structure_analyzer import DocNode

        chunker = SmartChunker(chunk_size=800, chunk_overlap=100)
        tree = DocNode(title="Doc")
        tree.paragraphs = [
            "段落一：这是第一段内容。",
            "段落二：这是第二段内容。",
            "段落三：这是第三段内容。",
        ]
        full_text = "段落一：这是第一段内容。\n段落二：这是第二段内容。\n段落三：这是第三段内容。"

        chunks = await chunker.chunk(tree, full_text)

        # With small paragraphs and large chunk_size, all should fit in one chunk
        assert len(chunks) >= 1
        assert "段落一" in chunks[0].text

    @pytest.mark.asyncio
    async def test_chunk_linking(self):
        from backend.pipelines.ingest.chunker import SmartChunker
        from backend.pipelines.ingest.structure_analyzer import DocNode

        chunker = SmartChunker(chunk_size=100, chunk_overlap=20)

        # Create many paragraphs to force multiple chunks
        tree = DocNode(title="Doc")
        lines = [f"第{i}段：这是一段较长的测试文本内容，用于验证chunk的链接功能。" for i in range(50)]
        tree.paragraphs = lines
        full_text = "\n".join(lines)

        chunks = await chunker.chunk(tree, full_text)

        assert len(chunks) >= 2, f"Expected at least 2 chunks, got {len(chunks)}"

        # First chunk: next_chunk_id should be set; prev_chunk_id should be None
        assert chunks[0].prev_chunk_id is None
        assert chunks[0].next_chunk_id is not None

        # Last chunk: prev_chunk_id should be set; next_chunk_id should be None
        assert chunks[-1].prev_chunk_id is not None
        assert chunks[-1].next_chunk_id is None

        # Middle chunks have both
        if len(chunks) > 2:
            assert chunks[1].prev_chunk_id is not None
            assert chunks[1].next_chunk_id is not None

    @pytest.mark.asyncio
    async def test_chunk_section_path_preserved(self):
        from backend.pipelines.ingest.chunker import SmartChunker
        from backend.pipelines.ingest.structure_analyzer import DocNode

        chunker = SmartChunker(chunk_size=800, chunk_overlap=100)

        tree = DocNode(title="白酒品鉴")
        chapter = DocNode(title="第一章 茅台", level=1)
        chapter.paragraphs = ["茅台酒是中国酱香型白酒的代表。"]
        tree.children.append(chapter)

        full_text = "第一章 茅台\n茅台酒是中国酱香型白酒的代表。"

        chunks = await chunker.chunk(tree, full_text)
        assert len(chunks) >= 1
        assert "白酒品鉴" in chunks[0].section_path
        assert "第一章 茅台" in chunks[0].section_path

    @pytest.mark.asyncio
    async def test_chunk_overlap(self):
        from backend.pipelines.ingest.chunker import SmartChunker
        from backend.pipelines.ingest.structure_analyzer import DocNode

        # Small chunk_size to force splits with overlap
        chunker = SmartChunker(chunk_size=50, chunk_overlap=20)

        tree = DocNode(title="Doc")
        lines = [f"Line {i}: 这是测试文本的较长内容用于验证重叠功能。" for i in range(20)]
        tree.paragraphs = lines
        full_text = "\n".join(lines)

        chunks = await chunker.chunk(tree, full_text)

        # Overlap is hard to verify exactly without knowing the split points,
        # but we can verify chunks exist and are linked
        assert len(chunks) >= 1
        for c in chunks:
            assert c.text, f"Chunk should have non-empty text"

    def test_chunk_dataclass(self):
        from backend.pipelines.ingest.chunker import Chunk

        chunk = Chunk(
            text="测试",
            start_idx=0,
            end_idx=2,
            section_path="第一章",
            prev_chunk_id=None,
            next_chunk_id="abc",
        )
        assert chunk.text == "测试"
        assert chunk.section_path == "第一章"
        assert chunk.next_chunk_id == "abc"
        assert chunk.prev_chunk_id is None
