"""Unit tests for the pipeline assembly (run_query_pipeline)."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestPipelineAssembly:
    """Structural tests for run_query_pipeline — async generator behavior."""

    @pytest.mark.asyncio
    async def test_pipeline_importable(self):
        """Ensure the function can be imported."""
        from backend.pipelines.query.pipeline import run_query_pipeline
        assert callable(run_query_pipeline)

    @pytest.mark.asyncio
    async def test_pipeline_is_async_generator(self):
        """Verify run_query_pipeline returns an async generator."""
        from backend.pipelines.query.pipeline import run_query_pipeline
        gen = run_query_pipeline(query="测试")
        from collections.abc import AsyncIterator
        assert isinstance(gen, AsyncIterator)

    @pytest.mark.asyncio
    @patch("backend.pipelines.query.pipeline.DashScopeEmbeddings")
    @patch("backend.pipelines.query.pipeline.get_redis")
    @patch("backend.pipelines.query.pipeline.FAQInterceptor")
    async def test_pipeline_faq_hit_short_circuit(
        self, MockFAQ, MockGetRedis, MockEmbeddings
    ):
        """When FAQ cache hits, pipeline yields thinking+faq_hit+done events."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        # Mock embedding
        mock_emb = MockEmbeddings.return_value
        mock_emb.embed_query.return_value = [0.1] * 10

        # Mock FAQ hit
        mock_faq = MockFAQ.return_value
        mock_faq.check = AsyncMock(return_value={
            "answer": "茅台酒产于贵州茅台镇，是大曲酱香型白酒的鼻祖。",
            "sources": [{"index": 1, "label": "来源A"}],
            "score": 0.97,
        })

        mock_redis = AsyncMock()
        MockGetRedis.return_value = mock_redis

        events = []
        async for event in run_query_pipeline(query="茅台产地"):
            events.append(event)

        event_types = [e["event"] for e in events]
        assert "thinking" in event_types
        assert "faq_hit" in event_types
        assert "done" in event_types
        # faq_hit event has the cached answer
        faq_event = [e for e in events if e["event"] == "faq_hit"][0]
        assert faq_event["data"]["hit"] is True
        assert "茅台酒产于" in faq_event["data"]["answer"]

    @pytest.mark.asyncio
    @patch("backend.pipelines.query.pipeline.Generator")
    @patch("backend.pipelines.query.pipeline.RerankerService")
    @patch("backend.pipelines.query.pipeline.HybridRetriever")
    @patch("backend.pipelines.query.pipeline.get_es")
    @patch("backend.pipelines.query.pipeline.DashScopeEmbeddings")
    @patch("backend.pipelines.query.pipeline.get_redis")
    @patch("backend.pipelines.query.pipeline.FAQInterceptor")
    async def test_pipeline_full_flow_events(
        self,
        MockFAQ,
        MockGetRedis,
        MockEmbeddings,
        MockGetES,
        MockHybridRetriever,
        MockReranker,
        MockGenerator,
    ):
        """Verify the full pipeline flow yields the expected sequence of event types."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        # Mock embedding
        mock_emb = MockEmbeddings.return_value
        mock_emb.embed_query.return_value = [0.1] * 1024

        # Mock FAQ miss
        mock_faq = MockFAQ.return_value
        mock_faq.check = AsyncMock(return_value=None)

        mock_redis = AsyncMock()
        MockGetRedis.return_value = mock_redis

        # Mock ES retrieval
        mock_retriever = MockHybridRetriever.return_value
        mock_retriever.retrieve = AsyncMock(return_value=[
            {
                "chunk_text": "茅台酒产于贵州仁怀",
                "metadata": {"document_id": "doc_001", "section_path": "ch1"},
                "score": 0.9,
            },
            {
                "chunk_text": "郎酒产于四川",
                "metadata": {"document_id": "doc_002", "section_path": "ch1"},
                "score": 0.8,
            },
        ])

        mock_es = AsyncMock()
        MockGetES.return_value = mock_es

        # Mock reranker
        mock_reranker = MockReranker.return_value
        mock_reranker.rerank = AsyncMock(return_value=[
            {"index": 0, "score": 0.95},
            {"index": 1, "score": 0.82},
        ])
        mock_reranker.close = AsyncMock()

        # Mock generator streaming
        mock_gen = MockGenerator.return_value

        async def mock_stream(context, query, history=None):
            yield "茅台酒"
            yield "产于贵州"

        mock_gen.generate_stream = mock_stream

        events = []
        async for event in run_query_pipeline(query="茅台产地"):
            events.append(event)
            if event["event"] == "done":
                break

        event_types = [e["event"] for e in events]
        assert "thinking" in event_types
        # faq miss event should be present
        faq_events = [e for e in events if e["event"] == "faq_hit"]
        assert len(faq_events) == 1
        assert faq_events[0]["data"]["hit"] is False
        assert "token" in event_types
        assert "done" in event_types

        # Verify emitted tokens
        token_events = [e for e in events if e["event"] == "token"]
        assert len(token_events) >= 1

        # Verify done event has expected fields
        done_event = events[-1]
        assert done_event["event"] == "done"
        assert "tokens_used" in done_event["data"]

    @pytest.mark.asyncio
    @patch("backend.pipelines.query.pipeline.DashScopeEmbeddings")
    @patch("backend.pipelines.query.pipeline.get_redis")
    @patch("backend.pipelines.query.pipeline.FAQInterceptor")
    async def test_pipeline_embedding_error(self, MockFAQ, MockGetRedis, MockEmbeddings):
        """When embedding fails, pipeline yields thinking + error events."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        mock_emb = MockEmbeddings.return_value
        mock_emb.embed_query.side_effect = RuntimeError("API key invalid")

        mock_redis = AsyncMock()
        MockGetRedis.return_value = mock_redis

        events = []
        async for event in run_query_pipeline(query="测试"):
            events.append(event)

        # Should yield thinking then error
        assert len(events) == 2
        assert events[0]["event"] == "thinking"
        assert events[1]["event"] == "error"
        assert "Embedding failed" in events[1]["data"]["message"]
