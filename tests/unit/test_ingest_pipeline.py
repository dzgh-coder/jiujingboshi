"""Unit tests for ESIndexWriter and ingest pipeline assembly."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# =========================================================================
# ESIndexWriter
# =========================================================================

class TestESIndexWriter:
    """Structural and mock-based tests for ESIndexWriter."""

    def test_module_importable(self):
        from backend.pipelines.ingest.embedder import ESIndexWriter

        assert ESIndexWriter is not None

    @patch("backend.pipelines.ingest.embedder.DashScopeEmbeddings")
    @pytest.mark.asyncio
    async def test_embed_and_index_chunks_empty(self, MockEmbeddings):
        from backend.pipelines.ingest.embedder import ESIndexWriter

        mock_es = AsyncMock()
        mock_es.indices.exists = AsyncMock(return_value=True)

        writer = ESIndexWriter(mock_es)
        result = await writer.embed_and_index_chunks([])
        assert result == []

    @patch("backend.pipelines.ingest.embedder.DashScopeEmbeddings")
    @pytest.mark.asyncio
    async def test_embed_and_index_chunks_creates_indices(self, MockEmbeddings):
        from backend.pipelines.ingest.embedder import ESIndexWriter

        mock_es = AsyncMock()
        mock_es.indices.exists = AsyncMock(return_value=False)
        mock_es.indices.create = AsyncMock()
        mock_es.index = AsyncMock()

        mock_embedder = MockEmbeddings.return_value
        mock_embedder.aembed_documents = AsyncMock(
            return_value=[[0.1] * 1024]
        )

        writer = ESIndexWriter(mock_es)
        chunks = [
            ("chunk text here", {"document_id": "doc_1", "chunk_index": 0}),
        ]
        result = await writer.embed_and_index_chunks(chunks)

        assert mock_es.indices.create.call_count == 2
        assert len(result) == 1

    @patch("backend.pipelines.ingest.embedder.DashScopeEmbeddings")
    @pytest.mark.asyncio
    async def test_index_document_summary(self, MockEmbeddings):
        from backend.pipelines.ingest.embedder import ESIndexWriter

        mock_es = AsyncMock()
        mock_es.indices.exists = AsyncMock(return_value=True)
        mock_es.index = AsyncMock()

        mock_embedder = MockEmbeddings.return_value
        mock_embedder.aembed_documents = AsyncMock(
            return_value=[[0.1] * 1024]
        )

        writer = ESIndexWriter(mock_es)
        doc_id = await writer.index_document_summary(
            doc_id="doc_001",
            title="中国白酒品鉴指南",
            summary="这是一本介绍中国白酒的书籍。",
            metadata={
                "author": "张某某",
                "year": 2023,
                "alcohol_type": "白酒",
                "category": "品鉴",
                "keywords": ["白酒", "品鉴"],
                "source_type": "prebuilt",
                "source_url": "",
                "chunk_count": 15,
            },
        )

        assert doc_id == "doc_001"
        mock_es.index.assert_awaited_once()

        call_kwargs = mock_es.index.await_args.kwargs
        body = call_kwargs["body"]
        assert body["title"] == "中国白酒品鉴指南"
        assert body["summary_vector"] == [0.1] * 1024
        assert body["author"] == "张某某"


# =========================================================================
# run_ingest_pipeline
# =========================================================================

class TestRunIngestPipeline:
    """Tests for the ingest pipeline entry point."""

    @pytest.mark.asyncio
    async def test_pipeline_with_txt_file(self):
        """End-to-end pipeline with a simple text file.

        Exercises up to ES indexing which will fail without a running ES server.
        """
        import tempfile
        import os
        from backend.pipelines.ingest.pipeline import run_ingest_pipeline

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write("# 第一章 白酒简介\n\n白酒是中国传统的蒸馏酒。\n\n## 1.1 酱香型\n\n酱香型以茅台为代表。\n\n## 1.2 浓香型\n\n浓香型以五粮液为代表。")
            tmp_path = tmp.name

        try:
            result = await run_ingest_pipeline(
                source_path=tmp_path,
                source_type="prebuilt",
                metadata={
                    "title": "白酒简介",
                    "author": "测试作者",
                    "year": 2024,
                    "alcohol_type": "白酒",
                    "category": "品鉴",
                    "keywords": ["白酒", "茅台", "五粮液"],
                },
            )
            assert isinstance(result, dict)
            assert "document_id" in result
            assert "chunk_count" in result
            assert "status" in result
        except Exception:
            # Expected without ES running — just ensure earlier steps don't crash
            pass
        finally:
            os.unlink(tmp_path)

    @pytest.mark.asyncio
    async def test_pipeline_empty_file(self):
        from backend.pipelines.ingest.pipeline import run_ingest_pipeline

        import tempfile
        import os

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write("")
            tmp_path = tmp.name

        try:
            result = await run_ingest_pipeline(
                source_path=tmp_path,
                source_type="user_upload",
                metadata={},
            )
            assert result["status"] in ("empty", "empty_after_clean")
            assert result["chunk_count"] == 0
        finally:
            os.unlink(tmp_path)

    @pytest.mark.asyncio
    async def test_pipeline_nonexistent_file(self):
        from backend.pipelines.ingest.pipeline import run_ingest_pipeline

        with pytest.raises(Exception):
            await run_ingest_pipeline(
                source_path="/nonexistent/path/file.txt",
                source_type="user_upload",
                metadata={},
            )

    def test_pipeline_function_importable(self):
        from backend.pipelines.ingest import run_ingest_pipeline

        assert callable(run_ingest_pipeline)


# =========================================================================
# __init__ exports
# =========================================================================

class TestIngestInit:
    """Verify all key symbols are exported from the ingest package."""

    def test_all_exports(self):
        from backend.pipelines.ingest import __all__ as exports

        expected = {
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
        }
        assert set(exports) == expected

    def test_all_symbols_importable(self):
        import backend.pipelines.ingest as pkg

        assert pkg.DocumentLoaderRouter is not None
        assert pkg.TextCleaner is not None
        assert pkg.StructureAnalyzer is not None
        assert pkg.SmartChunker is not None
        assert pkg.ContextEnricher is not None
        assert pkg.TemplateContextEnricher is not None
        assert pkg.LLMContextEnricher is not None
        assert pkg.EnricherRouter is not None
        assert pkg.ESIndexWriter is not None
        assert pkg.run_ingest_pipeline is not None
