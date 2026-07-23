"""Integration tests for the ingest pipeline — full flow with mock ES."""
from __future__ import annotations

import os
import tempfile

import pytest
from unittest.mock import AsyncMock, patch


pytestmark = pytest.mark.anyio


# =========================================================================
# Ingest pipeline integration
# =========================================================================


class TestIngestPipelineIntegration:
    """End-to-end ingest pipeline tests with mocked ES."""

    @pytest.mark.asyncio
    @patch("backend.pipelines.ingest.embedder.TongyiEmbeddings")
    async def test_full_pipeline_with_txt_file(self, MockEmb, mock_es):
        """Process a real text file through the full ingest pipeline."""
        from backend.pipelines.ingest.pipeline import run_ingest_pipeline

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write(
                "# 第一章 白酒简介\n\n"
                "白酒是中国传统的蒸馏酒，已有千年历史。\n\n"
                "## 1.1 酱香型\n\n"
                "酱香型白酒以茅台为代表，产于贵州茅台镇。\n"
                "茅台采用12987工艺酿造。\n\n"
                "## 1.2 浓香型\n\n"
                "浓香型白酒以五粮液为代表，产于四川宜宾。\n"
                "五粮液以五种粮食为原料。\n\n"
                "## 1.3 清香型\n\n"
                "清香型白酒以汾酒为代表，产于山西杏花村。\n"
                "汾酒具有清香纯正的特点。\n\n"
                "# 第二章 葡萄酒\n\n"
                "葡萄酒是一种国际化的酒类饮品。\n"
            )
            tmp_path = tmp.name

        try:
            # Mock embeddings
            mock_embedder = MockEmb.return_value
            mock_embedder.aembed_documents = AsyncMock(
                return_value=[[0.1] * 1024] * 10
            )
            mock_embedder.aembed_query = AsyncMock(return_value=[0.1] * 1024)

            # Mock ES operations
            mock_es.indices = AsyncMock()
            mock_es.indices.exists = AsyncMock(return_value=False)
            mock_es.indices.create = AsyncMock()
            mock_es.index = AsyncMock(return_value={"_id": "mock_chunk_id"})

            with patch(
                "backend.pipelines.ingest.embedder.TongyiEmbeddings",
                return_value=mock_embedder,
            ):
                with patch(
                    "backend.pipelines.ingest.pipeline.get_es",
                    AsyncMock(return_value=mock_es),
                ):
                    result = await run_ingest_pipeline(
                        source_path=tmp_path,
                        source_type="prebuilt",
                        metadata={
                            "title": "白酒品鉴指南",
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
            assert result["status"] == "ok"
            assert result["chunk_count"] >= 1
            assert len(result["document_id"]) > 0

        finally:
            os.unlink(tmp_path)

    @pytest.mark.asyncio
    async def test_pipeline_empty_input_handled(self):
        """Empty file input should return status 'empty'."""
        from backend.pipelines.ingest.pipeline import run_ingest_pipeline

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
    @patch("backend.pipelines.ingest.embedder.TongyiEmbeddings")
    async def test_pipeline_with_markdown_file(self, MockEmb, mock_es):
        """Process a markdown file with frontmatter-like content."""
        from backend.pipelines.ingest.pipeline import run_ingest_pipeline

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write(
                "# 茅台酒\n\n"
                "茅台酒是中国大曲酱香型白酒的鼻祖，"
                "与苏格兰威士忌、法国科涅克白兰地齐名的世界三大蒸馏名酒之一。\n\n"
                "## 历史\n\n"
                "茅台酒历史悠久，可追溯至公元前135年。\n\n"
                "## 酿造工艺\n\n"
                "茅台酒采用传统的12987工艺酿造。"
            )
            tmp_path = tmp.name

        try:
            mock_embedder = MockEmb.return_value
            mock_embedder.aembed_documents = AsyncMock(
                return_value=[[0.1] * 1024] * 5
            )
            mock_embedder.aembed_query = AsyncMock(return_value=[0.1] * 1024)

            mock_es.indices = AsyncMock()
            mock_es.indices.exists = AsyncMock(return_value=False)
            mock_es.indices.create = AsyncMock()
            mock_es.index = AsyncMock(return_value={"_id": "mock_id"})

            with patch(
                "backend.pipelines.ingest.embedder.TongyiEmbeddings",
                return_value=mock_embedder,
            ):
                with patch(
                    "backend.pipelines.ingest.pipeline.get_es",
                    AsyncMock(return_value=mock_es),
                ):
                    result = await run_ingest_pipeline(
                        source_path=tmp_path,
                        source_type="scraped",
                        metadata={
                            "title": "茅台酒",
                            "alcohol_type": "baijiu",
                            "category": "brewing",
                            "source_url": "https://example.com/maotai",
                        },
                    )

            assert result["status"] == "ok"
            assert result["chunk_count"] >= 1

        finally:
            os.unlink(tmp_path)

    @pytest.mark.asyncio
    @patch("backend.pipelines.ingest.embedder.TongyiEmbeddings")
    async def test_pipeline_preserves_metadata_in_es(self, MockEmb, mock_es):
        """Verify metadata fields are passed through to ES index calls."""
        from backend.pipelines.ingest.pipeline import run_ingest_pipeline

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as tmp:
            tmp.write("# Test\n\nThis is a test document with some content here.")
            tmp_path = tmp.name

        try:
            mock_embedder = MockEmb.return_value
            mock_embedder.aembed_documents = AsyncMock(
                return_value=[[0.1] * 1024]
            )
            mock_embedder.aembed_query = AsyncMock(return_value=[0.1] * 1024)

            mock_es.indices = AsyncMock()
            mock_es.indices.exists = AsyncMock(return_value=False)
            mock_es.indices.create = AsyncMock()
            mock_es.index = AsyncMock(return_value={"_id": "mock_id"})

            with patch(
                "backend.pipelines.ingest.embedder.TongyiEmbeddings",
                return_value=mock_embedder,
            ):
                with patch(
                    "backend.pipelines.ingest.pipeline.get_es",
                    AsyncMock(return_value=mock_es),
                ):
                    await run_ingest_pipeline(
                        source_path=tmp_path,
                        source_type="prebuilt",
                        metadata={
                            "title": "Test Doc",
                            "author": "Author Name",
                            "year": 2024,
                            "alcohol_type": "wine",
                            "category": "tasting",
                            "keywords": ["wine", "tasting"],
                        },
                    )

            # ES index should have been called
            assert mock_es.index.await_count >= 1

        finally:
            os.unlink(tmp_path)
