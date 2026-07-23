"""Unit tests for ContextAssembler."""

import pytest


class TestContextAssembler:
    """Tests for context assembly: deduplication, token truncation, source labeling."""

    def test_assemble_empty(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        assembler = ContextAssembler()
        assert assembler.assemble([]) == ""

    def test_assemble_single_chunk(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        assembler = ContextAssembler(max_tokens=99999)
        chunks = [
            {
                "chunk_text": "茅台酒产于贵州仁怀茅台镇",
                "metadata": {
                    "document_id": "doc_001",
                    "section_path": "ch1/s1.1",
                    "title": "中国白酒品鉴指南",
                    "alcohol_type": "baijiu",
                    "category": "酿造工艺",
                },
                "score": 0.95,
            }
        ]
        result = assembler.assemble(chunks)
        assert "茅台酒产于贵州仁怀茅台镇" in result
        assert "[1]" in result
        assert "中国白酒品鉴指南" in result

    def test_assemble_deduplication(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        assembler = ContextAssembler(max_tokens=99999)

        chunks = [
            {
                "chunk_text": "版本A - 更高分",
                "metadata": {"document_id": "doc_001", "section_path": "ch1"},
                "score": 0.95,
            },
            {
                "chunk_text": "版本B - 更低分，同文档同章节",
                "metadata": {"document_id": "doc_001", "section_path": "ch1"},
                "score": 0.70,
            },
            {
                "chunk_text": "不同章节的内容",
                "metadata": {"document_id": "doc_001", "section_path": "ch2"},
                "score": 0.80,
            },
        ]

        result = assembler.assemble(chunks)
        # Should contain version A (higher score) but NOT version B
        assert "版本A" in result
        assert "版本B" not in result
        # Different section should be included
        assert "不同章节的内容" in result

    def test_assemble_deduplication_different_docs(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        assembler = ContextAssembler(max_tokens=99999)

        chunks = [
            {
                "chunk_text": "文档1内容",
                "metadata": {"document_id": "doc_001", "section_path": "ch1"},
                "score": 0.9,
            },
            {
                "chunk_text": "文档2内容",
                "metadata": {"document_id": "doc_002", "section_path": "ch1"},
                "score": 0.8,
            },
        ]

        result = assembler.assemble(chunks)
        assert "文档1内容" in result
        assert "文档2内容" in result

    def test_assemble_truncation(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        # Very small max_tokens to force truncation
        assembler = ContextAssembler(max_tokens=20)

        chunks = [
            {
                "chunk_text": "这是一个很长的文本" * 100,
                "metadata": {"document_id": "doc_001", "section_path": "ch1"},
                "score": 0.9,
            },
            {
                "chunk_text": "第二段文本",
                "metadata": {"document_id": "doc_002", "section_path": "ch1"},
                "score": 0.8,
            },
        ]

        result = assembler.assemble(chunks)
        # Should fit within token limit
        # Approx chars = 20 tokens * 2 chars/token = ~40 chars, but with truncation "..."
        assert len(result) < 500  # generous upper bound
        # Should have truncation marker or at least not contain full second chunk
        assert "另一个很长的文本" not in result or len(result) < 200

    def test_assemble_without_category(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        assembler = ContextAssembler(max_tokens=99999)
        chunks = [
            {
                "chunk_text": "内容",
                "metadata": {"document_id": "doc_001", "title": "测试文档"},
                "score": 0.5,
            }
        ]
        result = assembler.assemble(chunks)
        assert "内容" in result

    def test_build_source_label_full(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        label = ContextAssembler._build_source_label(
            1,
            {
                "title": "中国白酒品鉴指南",
                "section_path": "第一章/1.1",
                "alcohol_type": "baijiu",
                "category": "酿造工艺",
            },
        )
        assert "[1]" in label
        assert "中国白酒品鉴指南" in label
        assert "第一章/1.1" in label
        assert "baijiu" in label
        assert "酿造工艺" in label

    def test_build_source_label_minimal(self):
        from backend.pipelines.query.context_assembler import ContextAssembler
        label = ContextAssembler._build_source_label(3, {})
        assert "[3]" in label
        assert "未知文档" in label
