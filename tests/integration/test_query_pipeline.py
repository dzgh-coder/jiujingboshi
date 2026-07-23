"""Integration tests for the full query pipeline with mocked external services.

Tests the complete flow from query embedding through FAQ check, retrieval,
reranking, generation, and post-processing.
"""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


pytestmark = pytest.mark.anyio


# =========================================================================
# Query pipeline integration
# =========================================================================


class TestQueryPipelineEndToEnd:
    """Full query pipeline tests with mocked ES, Redis, and LLMs."""

    @pytest.mark.asyncio
    async def test_faq_hit_short_circuits_pipeline(self, mock_redis_with_faq_hit):
        """When FAQ cache has a match, pipeline returns cached answer without ES/LLM calls."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        mock_redis = mock_redis_with_faq_hit

        with patch("backend.pipelines.query.pipeline.DashScopeEmbeddings") as MockEmb:
            mock_emb = MockEmb.return_value
            mock_emb.embed_query.return_value = [0.1] * 1024

            with patch(
                "backend.pipelines.query.pipeline.get_redis",
                AsyncMock(return_value=mock_redis),
            ):
                events = []
                async for event in run_query_pipeline(query="茅台产地"):
                    events.append(event)
                    if event["event"] == "done":
                        break

        event_types = [e["event"] for e in events]
        assert "thinking" in event_types
        assert "faq_hit" in event_types

        faq_events = [e for e in events if e["event"] == "faq_hit"]
        assert len(faq_events) >= 1
        # At least one faq_hit event should have hit=True
        hit_events = [e for e in faq_events if e["data"].get("hit")]
        assert len(hit_events) >= 1

    @pytest.mark.asyncio
    async def test_full_pipeline_with_no_faq_hit(
        self, mock_redis, mock_es_with_results
    ):
        """Test full pipeline: embedding -> faq miss -> retrieve -> rerank -> generate."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        with patch("backend.pipelines.query.pipeline.DashScopeEmbeddings") as MockEmb:
            mock_emb = MockEmb.return_value
            mock_emb.embed_query.return_value = [0.1] * 1024

            with patch(
                "backend.pipelines.query.pipeline.get_redis",
                AsyncMock(return_value=mock_redis),
            ):
                with patch(
                    "backend.pipelines.query.pipeline.get_es",
                    AsyncMock(return_value=mock_es_with_results),
                ):
                    with patch(
                        "backend.pipelines.query.pipeline.RerankerService"
                    ) as MockRerank:
                        mock_reranker = MockRerank.return_value
                        mock_reranker.rerank = AsyncMock(
                            return_value=[
                                {"index": 0, "score": 0.95},
                                {"index": 1, "score": 0.82},
                                {"index": 2, "score": 0.72},
                            ]
                        )
                        mock_reranker.close = AsyncMock()

                        with patch(
                            "backend.pipelines.query.pipeline.Generator"
                        ) as MockGen:
                            mock_gen = MockGen.return_value

                            async def mock_stream(context, query, history=None):
                                yield "茅台酒"
                                yield "产于贵州仁怀"

                            mock_gen.generate_stream = mock_stream

                            events = []
                            async for event in run_query_pipeline(
                                query="茅台酿造工艺"
                            ):
                                events.append(event)
                                if event["event"] == "done":
                                    break

        event_types = [e["event"] for e in events]
        assert "thinking" in event_types
        assert "faq_hit" in event_types  # faq miss event
        assert "token" in event_types
        assert "done" in event_types

        # Verify token content
        token_events = [e for e in events if e["event"] == "token"]
        tokens = [e["data"]["content"] for e in token_events]
        assert "茅台酒" in "".join(tokens)
        assert "产于贵州仁怀" in "".join(tokens)

    @pytest.mark.asyncio
    async def test_embedding_error_handled(self, mock_redis):
        """When embedding fails, pipeline yields an error event."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        with patch("backend.pipelines.query.pipeline.DashScopeEmbeddings") as MockEmb:
            mock_emb = MockEmb.return_value
            mock_emb.embed_query.side_effect = RuntimeError("API key invalid")

            with patch(
                "backend.pipelines.query.pipeline.get_redis",
                AsyncMock(return_value=mock_redis),
            ):
                events = []
                async for event in run_query_pipeline(query="测试"):
                    events.append(event)

        assert len(events) >= 1
        error_events = [e for e in events if e["event"] == "error"]
        assert len(error_events) == 1
        assert "Embedding failed" in error_events[0]["data"]["message"]

    @pytest.mark.asyncio
    async def test_no_chunks_found_returns_error(self, mock_redis):
        """When ES returns no results, pipeline yields a user-friendly error."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        # Empty ES
        empty_es = AsyncMock()
        empty_es.search = AsyncMock(return_value={"hits": {"hits": []}})

        with patch("backend.pipelines.query.pipeline.DashScopeEmbeddings") as MockEmb:
            mock_emb = MockEmb.return_value
            mock_emb.embed_query.return_value = [0.1] * 1024

            with patch(
                "backend.pipelines.query.pipeline.get_redis",
                AsyncMock(return_value=mock_redis),
            ):
                with patch(
                    "backend.pipelines.query.pipeline.get_es",
                    AsyncMock(return_value=empty_es),
                ):
                    events = []
                    async for event in run_query_pipeline(query="不存在的查询"):
                        events.append(event)

        error_events = [e for e in events if e["event"] == "error"]
        assert len(error_events) >= 1
        assert "未找到相关文档" in error_events[0]["data"]["message"]

    @pytest.mark.asyncio
    async def test_events_have_valid_structure(self, mock_redis, mock_es_with_results):
        """Every yielded event has 'event' (str) and 'data' (dict)."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        with patch("backend.pipelines.query.pipeline.DashScopeEmbeddings") as MockEmb:
            mock_emb = MockEmb.return_value
            mock_emb.embed_query.return_value = [0.1] * 1024

            with patch(
                "backend.pipelines.query.pipeline.get_redis",
                AsyncMock(return_value=mock_redis),
            ):
                with patch(
                    "backend.pipelines.query.pipeline.get_es",
                    AsyncMock(return_value=mock_es_with_results),
                ):
                    with patch(
                        "backend.pipelines.query.pipeline.RerankerService"
                    ) as MockRerank:
                        mock_reranker = MockRerank.return_value
                        mock_reranker.rerank = AsyncMock(
                            return_value=[{"index": 0, "score": 0.95}]
                        )
                        mock_reranker.close = AsyncMock()

                        with patch(
                            "backend.pipelines.query.pipeline.Generator"
                        ) as MockGen:
                            mock_gen = MockGen.return_value

                            async def mock_stream(context, query, history=None):
                                yield "测试"

                            mock_gen.generate_stream = mock_stream

                            events = []
                            async for event in run_query_pipeline(query="测试"):
                                events.append(event)
                                if event["event"] == "done":
                                    break

        for evt in events:
            assert "event" in evt
            assert "data" in evt
            assert isinstance(evt["event"], str)
            assert isinstance(evt["data"], dict)

    @pytest.mark.asyncio
    async def test_thinking_events_report_progress(self, mock_redis, mock_es_with_results):
        """Thinking events report step names (embedding, faq_check, retrieving, etc.)."""
        from backend.pipelines.query.pipeline import run_query_pipeline

        with patch("backend.pipelines.query.pipeline.DashScopeEmbeddings") as MockEmb:
            mock_emb = MockEmb.return_value
            mock_emb.embed_query.return_value = [0.1] * 1024

            with patch(
                "backend.pipelines.query.pipeline.get_redis",
                AsyncMock(return_value=mock_redis),
            ):
                with patch(
                    "backend.pipelines.query.pipeline.get_es",
                    AsyncMock(return_value=mock_es_with_results),
                ):
                    with patch(
                        "backend.pipelines.query.pipeline.RerankerService"
                    ) as MockRerank:
                        mock_reranker = MockRerank.return_value
                        mock_reranker.rerank = AsyncMock(
                            return_value=[{"index": 0, "score": 0.95}]
                        )
                        mock_reranker.close = AsyncMock()

                        with patch(
                            "backend.pipelines.query.pipeline.Generator"
                        ) as MockGen:
                            mock_gen = MockGen.return_value

                            async def mock_stream(context, query, history=None):
                                yield "测试"

                            mock_gen.generate_stream = mock_stream

                            events = []
                            async for event in run_query_pipeline(query="测试"):
                                events.append(event)
                                if event["event"] == "done":
                                    break

        thinking_events = [e for e in events if e["event"] == "thinking"]
        steps = [
            e["data"].get("step", "")
            for e in thinking_events
        ]
        assert "embedding" in steps
        assert "faq_check" in steps
        assert "retrieving" in steps
