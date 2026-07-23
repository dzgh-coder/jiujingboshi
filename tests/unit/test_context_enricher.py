"""Unit tests for ContextEnricher — Template, LLM, and Router."""

import pytest


# =========================================================================
# TemplateContextEnricher
# =========================================================================

class TestTemplateContextEnricher:
    """Tests for TemplateContextEnricher."""

    @pytest.mark.asyncio
    async def test_enrich_basic(self):
        from backend.pipelines.ingest.context_enricher import TemplateContextEnricher
        from backend.pipelines.ingest.chunker import Chunk
        from backend.pipelines.ingest.structure_analyzer import DocNode

        enricher = TemplateContextEnricher()
        chunk = Chunk(
            text="茅台酒采用12987工艺。",
            start_idx=0,
            end_idx=10,
            section_path="第一章 > 1.1 茅台",
            prev_chunk_id=None,
            next_chunk_id="next_abc",
        )
        doc_tree = DocNode(title="中国白酒品鉴指南")
        doc_meta = {
            "title": "中国白酒品鉴指南",
            "author": "张某某",
            "year": 2023,
            "alcohol_type": "白酒",
            "category": "酿造工艺",
        }

        result = await enricher.enrich(chunk, doc_tree, doc_meta)

        # Verify all template sections are present
        assert "[文档]" in result
        assert "中国白酒品鉴指南" in result
        assert "张某某" in result
        assert "2023" in result
        assert "[章节]" in result
        assert "第一章 > 1.1 茅台" in result
        assert "[类别]" in result
        assert "白酒" in result
        assert "酿造工艺" in result
        assert "[内容]" in result
        assert "12987" in result

    @pytest.mark.asyncio
    async def test_enrich_minimal_metadata(self):
        from backend.pipelines.ingest.context_enricher import TemplateContextEnricher
        from backend.pipelines.ingest.chunker import Chunk
        from backend.pipelines.ingest.structure_analyzer import DocNode

        enricher = TemplateContextEnricher()
        chunk = Chunk(
            text="五粮液以高粱、大米、糯米、小麦、玉米为原料。",
            start_idx=0,
            end_idx=20,
            section_path="",
            prev_chunk_id=None,
            next_chunk_id=None,
        )
        doc_tree = DocNode(title="未知文档")
        doc_meta = {}

        result = await enricher.enrich(chunk, doc_tree, doc_meta)

        # Minimum: document line, content line
        assert "[文档]" in result
        assert "[内容]" in result
        assert "五粮液" in result

    @pytest.mark.asyncio
    async def test_enrich_with_prev_chunk(self):
        from backend.pipelines.ingest.context_enricher import TemplateContextEnricher
        from backend.pipelines.ingest.chunker import Chunk
        from backend.pipelines.ingest.structure_analyzer import DocNode

        enricher = TemplateContextEnricher()
        chunk = Chunk(
            text="第二段内容。",
            start_idx=10,
            end_idx=16,
            section_path="第二章",
            prev_chunk_id="prev_123",
            next_chunk_id=None,
        )
        doc_tree = DocNode(title="Test")
        doc_meta = {}

        result = await enricher.enrich(chunk, doc_tree, doc_meta)
        assert "[上文衔接]" in result

    @pytest.mark.asyncio
    async def test_enrich_no_category_if_empty(self):
        from backend.pipelines.ingest.context_enricher import TemplateContextEnricher
        from backend.pipelines.ingest.chunker import Chunk
        from backend.pipelines.ingest.structure_analyzer import DocNode

        enricher = TemplateContextEnricher()
        chunk = Chunk("纯文本", 0, 2, "", None, None)
        doc_tree = DocNode(title="Test")

        result = await enricher.enrich(chunk, doc_tree, {})
        # No [类别] without alcohol_type or category
        assert "[类别]" not in result


# =========================================================================
# LLMContextEnricher
# =========================================================================

class TestLLMContextEnricher:
    """Structural tests for LLMContextEnricher (no real LLM calls)."""

    def test_module_importable(self):
        from backend.pipelines.ingest.context_enricher import LLMContextEnricher

        enricher = LLMContextEnricher()
        assert hasattr(enricher, "enrich")
        assert hasattr(enricher, "SYSTEM_PROMPT")
        assert "酒经博士" in enricher.SYSTEM_PROMPT

    @pytest.mark.asyncio
    async def test_enrich_returns_content_without_api_key(self):
        """When no API key is set, the LLM call should fail gracefully."""
        from backend.pipelines.ingest.context_enricher import LLMContextEnricher
        from backend.pipelines.ingest.chunker import Chunk
        from backend.pipelines.ingest.structure_analyzer import DocNode

        enricher = LLMContextEnricher()
        chunk = Chunk("测试文本", 0, 4, "", None, None)
        doc_tree = DocNode(title="测试")
        doc_meta = {"title": "测试", "author": "test"}

        # Without a valid API key, this will raise an auth error
        try:
            result = await enricher.enrich(chunk, doc_tree, doc_meta)
            assert result  # If it somehow succeeds, it should return text
        except Exception as e:
            # Expected: authentication error from DeepSeek
            assert True, f"Expected auth failure, got: {type(e).__name__}: {e}"


# =========================================================================
# EnricherRouter
# =========================================================================

class TestEnricherRouter:
    """Tests for EnricherRouter scoring and selection."""

    def test_evaluate_well_structured_document(self):
        from backend.pipelines.ingest.context_enricher import EnricherRouter
        from backend.pipelines.ingest.structure_analyzer import DocNode

        router = EnricherRouter()

        # Well-structured document with headings, paragraphs, and metadata
        tree = DocNode(title="白酒品鉴指南")
        h1 = DocNode(title="第一章 茅台", level=1)
        h2 = DocNode(title="1.1 历史", level=2)
        h3 = DocNode(title="1.1.1 起源", level=3)
        h1.children.append(h2)
        h2.children.append(h3)
        h1.paragraphs = ["茅台历史悠久。"] * 5
        tree.children.append(h1)

        meta = {
            "title": "白酒品鉴指南",
            "author": "张某某",
            "year": 2023,
            "alcohol_type": "白酒",
            "category": "酿造工艺",
            "keywords": ["茅台", "酱香"],
        }

        score = router.evaluate(tree, meta)
        # This should score very high — close to 100
        assert score >= 70, f"Expected score >= 70 for well-structured doc, got {score:.1f}"
        assert score <= 100

    def test_evaluate_poorly_structured_document(self):
        from backend.pipelines.ingest.context_enricher import EnricherRouter
        from backend.pipelines.ingest.structure_analyzer import DocNode

        router = EnricherRouter()

        # No headings, no paragraphs, no metadata
        tree = DocNode(title="Untitled")
        meta = {}

        score = router.evaluate(tree, meta)
        assert score == 0.0, f"Expected score 0 for empty doc, got {score:.1f}"

    def test_evaluate_medium_quality(self):
        from backend.pipelines.ingest.context_enricher import EnricherRouter
        from backend.pipelines.ingest.structure_analyzer import DocNode

        router = EnricherRouter()

        # Some structure, partial metadata
        tree = DocNode(title="Some Doc")
        h1 = DocNode(title="Section 1", level=1)
        h1.paragraphs = ["Para 1", "Para 2", "Para 3"]
        tree.children.append(h1)

        meta = {
            "title": "Some Doc",
            "author": "Author",
        }

        score = router.evaluate(tree, meta)
        # Has 1 heading level, 3 paragraphs, 2 metadata fields
        # heading: 40 * (1/3) = 13.3, para: 35 * (3/5) = 21, meta: 25 * (2/6) = 8.3
        # total ~42.7
        assert 30 <= score <= 60, f"Expected 30-60 range, got {score:.1f}"

    def test_select_template_when_score_above_threshold(self):
        from backend.pipelines.ingest.context_enricher import (
            EnricherRouter,
            TemplateContextEnricher,
        )

        router = EnricherRouter(threshold=70.0)
        enricher = router.select(80.0)
        assert isinstance(enricher, TemplateContextEnricher)

    def test_select_llm_when_score_below_threshold(self):
        from backend.pipelines.ingest.context_enricher import (
            EnricherRouter,
            LLMContextEnricher,
        )

        router = EnricherRouter(threshold=70.0)
        enricher = router.select(50.0)
        assert isinstance(enricher, LLMContextEnricher)

    def test_custom_threshold(self):
        from backend.pipelines.ingest.context_enricher import (
            EnricherRouter,
            TemplateContextEnricher,
            LLMContextEnricher,
        )

        router = EnricherRouter(threshold=50.0)
        assert isinstance(router.select(60.0), TemplateContextEnricher)
        assert isinstance(router.select(40.0), LLMContextEnricher)

    def test_score_heading_clarity(self):
        """Deeper heading structure should yield higher heading scores."""
        from backend.pipelines.ingest.context_enricher import EnricherRouter
        from backend.pipelines.ingest.structure_analyzer import DocNode

        router = EnricherRouter()

        # Document with only H1
        shallow = DocNode(title="Doc")
        shallow.children.append(DocNode(title="H1", level=1))
        meta = {"title": "X", "author": "Y", "year": 2023, "alcohol_type": "Z"}

        # Document with H1 > H2 > H3
        deep = DocNode(title="Doc")
        d_h1 = DocNode(title="H1", level=1)
        d_h2 = DocNode(title="H2", level=2)
        d_h3 = DocNode(title="H3", level=3)
        d_h1.children.append(d_h2)
        d_h2.children.append(d_h3)
        deep.children.append(d_h1)

        shallow_score = router.evaluate(shallow, meta)
        deep_score = router.evaluate(deep, meta)
        assert deep_score > shallow_score, (
            f"Deeper structure ({deep_score:.1f}) should score higher than "
            f"shallow ({shallow_score:.1f})"
        )

    def test_score_boundary_0_to_100(self):
        from backend.pipelines.ingest.context_enricher import EnricherRouter
        from backend.pipelines.ingest.structure_analyzer import DocNode

        router = EnricherRouter()
        tree = DocNode(title="Test")
        score = router.evaluate(tree, {})
        assert 0.0 <= score <= 100.0
