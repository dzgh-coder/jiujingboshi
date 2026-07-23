"""Unit tests for RerankerService."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock


class TestRerankerService:
    """Tests for RerankerService rerank logic."""

    def test_instantiation(self):
        from backend.pipelines.query.reranker import RerankerService
        service = RerankerService()
        assert service.reranker_url is not None
        assert "rerank" in service.reranker_url

    @pytest.mark.asyncio
    async def test_rerank_empty_passages(self):
        from backend.pipelines.query.reranker import RerankerService
        service = RerankerService()
        result = await service.rerank("test", [], top_k=5)
        assert result == []

    @pytest.mark.asyncio
    async def test_rerank_successful_response(self):
        from backend.pipelines.query.reranker import RerankerService

        service = RerankerService()
        mock_response = MagicMock()
        mock_response.json.return_value = [
            {"index": 2, "score": 0.95},
            {"index": 0, "score": 0.88},
            {"index": 1, "score": 0.72},
        ]
        mock_response.raise_for_status.return_value = None

        service.client.post = AsyncMock(return_value=mock_response)

        result = await service.rerank("茅台", ["text A", "text B", "text C"], top_k=2)
        assert len(result) == 2
        # Sorted by score desc
        assert result[0]["index"] == 2
        assert result[0]["score"] == 0.95
        assert result[1]["index"] == 0
        assert result[1]["score"] == 0.88

    @pytest.mark.asyncio
    async def test_rerank_response_with_results_wrapper(self):
        from backend.pipelines.query.reranker import RerankerService

        service = RerankerService()
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {"index": 1, "score": 0.92},
                {"index": 0, "score": 0.85},
            ]
        }
        mock_response.raise_for_status.return_value = None
        service.client.post = AsyncMock(return_value=mock_response)

        result = await service.rerank("test", ["A", "B"], top_k=2)
        assert len(result) == 2
        assert result[0]["index"] == 1

    @pytest.mark.asyncio
    async def test_rerank_fallback_on_error(self):
        from backend.pipelines.query.reranker import RerankerService

        service = RerankerService()
        service.client.post = AsyncMock(side_effect=Exception("Connection refused"))

        result = await service.rerank("test", ["A", "B", "C", "D", "E"], top_k=3)
        # Falls back to original order with decaying scores
        assert len(result) == 3
        assert result[0]["index"] == 0
        assert result[0]["score"] == pytest.approx(1.0)
        assert result[1]["index"] == 1
        assert result[1]["score"] == pytest.approx(0.99)
        assert result[2]["index"] == 2
        assert result[2]["score"] == pytest.approx(0.98)

    @pytest.mark.asyncio
    async def test_close(self):
        from backend.pipelines.query.reranker import RerankerService
        service = RerankerService()
        service.client.aclose = AsyncMock()
        await service.close()
        service.client.aclose.assert_awaited_once()
