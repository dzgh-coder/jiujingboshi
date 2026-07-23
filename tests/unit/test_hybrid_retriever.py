"""Unit tests for HybridRetriever: RRF fusion and ES query building (no ES connection needed)."""

import pytest
from unittest.mock import AsyncMock


class TestRRFFusion:
    """Tests for the RRF fusion algorithm logic."""

    def test_rrf_fuse_basic(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever

        dense = [
            {"_id": "a", "chunk_text": "text A", "metadata": {}, "score": 0.9},
            {"_id": "b", "chunk_text": "text B", "metadata": {}, "score": 0.8},
        ]
        sparse = [
            {"_id": "c", "chunk_text": "text C", "metadata": {}, "score": 3.0},
            {"_id": "a", "chunk_text": "text A", "metadata": {}, "score": 2.0},
        ]

        result = HybridRetriever._rrf_fuse(dense, sparse, top_k=3)

        assert len(result) == 3
        # "a" appears in both lists (rank 0 in dense, rank 1 in sparse)
        # RRF("a") = 1/(60+1) + 1/(60+2) ≈ 0.01639 + 0.01613 = 0.03252
        assert result[0]["chunk_text"] == "text A"  # "a" should win

    def test_rrf_fuse_empty_lists(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever

        result = HybridRetriever._rrf_fuse([], [], top_k=5)
        assert result == []

    def test_rrf_fuse_only_dense(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever

        dense = [
            {"_id": "x", "chunk_text": "X", "metadata": {}, "score": 0.5},
            {"_id": "y", "chunk_text": "Y", "metadata": {}, "score": 0.3},
        ]
        result = HybridRetriever._rrf_fuse(dense, [], top_k=2)
        assert len(result) == 2
        assert result[0]["chunk_text"] == "X"
        assert result[1]["chunk_text"] == "Y"

    def test_rrf_fuse_truncates_to_top_k(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever

        dense = [{"_id": f"d{i}", "chunk_text": f"D{i}", "metadata": {}, "score": 1.0} for i in range(10)]
        sparse = [{"_id": f"s{i}", "chunk_text": f"S{i}", "metadata": {}, "score": 1.0} for i in range(5)]
        result = HybridRetriever._rrf_fuse(dense, sparse, top_k=3)
        assert len(result) == 3

    def test_rrf_score_descending(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever

        dense = [{"_id": f"d{i}", "chunk_text": f"D{i}", "metadata": {}, "score": 1.0} for i in range(5)]
        result = HybridRetriever._rrf_fuse(dense, [], top_k=5)
        scores = [r["score"] for r in result]
        assert scores == sorted(scores, reverse=True)


class TestBuildFilter:
    """Tests for ES filter construction from user-supplied dict."""

    def test_build_filter_none(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        assert HybridRetriever._build_filter(None) is None

    def test_build_filter_empty(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        assert HybridRetriever._build_filter({}) is None

    def test_build_filter_scalar(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        result = HybridRetriever._build_filter({"status": "published"})
        assert result == [{"term": {"status": "published"}}]

    def test_build_filter_list(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        result = HybridRetriever._build_filter({"alcohol_type": ["baijiu", "wine"]})
        assert result == [{"terms": {"alcohol_type": ["baijiu", "wine"]}}]

    def test_build_filter_mixed(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        result = HybridRetriever._build_filter({
            "status": "published",
            "alcohol_type": ["baijiu", "wine"],
        })
        assert len(result) == 2
        assert {"term": {"status": "published"}} in result
        assert {"terms": {"alcohol_type": ["baijiu", "wine"]}} in result


class TestParseHits:
    """Tests for ES response parsing."""

    def test_parse_hits_empty(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        resp = {"hits": {"hits": []}}
        result = HybridRetriever._parse_hits(resp, "_score")
        assert result == []

    def test_parse_hits_with_results(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        resp = {
            "hits": {
                "hits": [
                    {
                        "_id": "abc123",
                        "_score": 0.95,
                        "_source": {
                            "chunk_text": "茅台酒产于贵州仁怀",
                            "chunk_vector": [0.1, 0.2],
                            "document_id": "doc_001",
                            "section_path": "ch1/s1.1",
                            "alcohol_type": "baijiu",
                            "status": "published",
                        },
                    }
                ]
            }
        }
        result = HybridRetriever._parse_hits(resp, "_score")
        assert len(result) == 1
        assert result[0]["chunk_text"] == "茅台酒产于贵州仁怀"
        assert result[0]["score"] == pytest.approx(0.95)
        assert result[0]["metadata"]["document_id"] == "doc_001"
        assert result[0]["metadata"]["section_path"] == "ch1/s1.1"
        # chunk_vector should be excluded from metadata
        assert "chunk_vector" not in result[0]["metadata"]
        assert "chunk_text" not in result[0]["metadata"]


class TestHybridRetriever:
    """Structural tests for HybridRetriever instantiation and retrieve method."""

    def test_instantiation_sets_index(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever
        from unittest.mock import MagicMock
        mock_es = MagicMock()
        retriever = HybridRetriever(mock_es)
        assert retriever.es is mock_es
        assert retriever.index_name is not None

    @pytest.mark.asyncio
    async def test_retrieve_calls_both_searches(self):
        from backend.pipelines.query.hybrid_retriever import HybridRetriever

        mock_es = AsyncMock()
        # Mock ES search to return empty
        mock_es.search.return_value = {"hits": {"hits": []}}
        retriever = HybridRetriever(mock_es)

        result = await retriever.retrieve(
            query="茅台",
            query_vector=[0.1] * 1024,
            filters={"status": "published"},
            top_k=5,
        )

        # Should have called search twice (dense + sparse)
        assert mock_es.search.call_count >= 2
        assert isinstance(result, list)
