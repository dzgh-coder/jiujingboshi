"""Hybrid Retriever: Elasticsearch kNN (dense) + BM25 (sparse) + Reciprocal Rank Fusion.

Combines semantic vector search and keyword-based BM25 search using RRF to
produce a unified ranked result list.
"""

import asyncio

from elasticsearch import AsyncElasticsearch

from backend.core.config import get_settings

settings = get_settings()


class HybridRetriever:
    """Hybrid retrieval combining dense (kNN) and sparse (BM25) ES queries via RRF."""

    def __init__(self, es: AsyncElasticsearch):
        self.es = es
        self.index_name = settings.es_index_chunks

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def retrieve(
        self,
        query: str,
        query_vector: list[float],
        filters: dict | None = None,
        top_k: int = 10,
    ) -> list[dict]:
        """Run dense + sparse retrieval, fuse with RRF, return top_k results.

        Each result dict: {"chunk_text": str, "metadata": dict, "score": float}
        """
        dense_results, sparse_results = await asyncio.gather(
            self._dense_search(query_vector, filters, top_k),
            self._sparse_search(query, filters, top_k),
        )

        fused = self._rrf_fuse(dense_results, sparse_results, top_k)
        return fused

    # ------------------------------------------------------------------
    # Dense search (kNN on chunk_vector)
    # ------------------------------------------------------------------

    async def _dense_search(
        self,
        query_vector: list[float],
        filters: dict | None,
        top_k: int,
    ) -> list[dict]:
        knn_query = {
            "field": "chunk_vector",
            "query_vector": query_vector,
            "k": top_k,
            "num_candidates": max(top_k * 2, 20),
        }

        es_filter = self._build_filter(filters)

        body: dict = {"knn": knn_query, "size": top_k}
        if es_filter:
            body["knn"]["filter"] = es_filter

        try:
            resp = await self.es.search(index=self.index_name, body=body, source=True)
        except Exception:
            return []

        return self._parse_hits(resp, score_field="_score")

    # ------------------------------------------------------------------
    # Sparse search (BM25 multi_match on chunk_text)
    # ------------------------------------------------------------------

    async def _sparse_search(
        self,
        query: str,
        filters: dict | None,
        top_k: int,
    ) -> list[dict]:
        must_clauses = [
            {"multi_match": {"query": query, "fields": ["chunk_text"], "type": "best_fields"}}
        ]

        es_filter = self._build_filter(filters)
        body: dict = {
            "size": top_k,
            "query": {
                "bool": {
                    "must": must_clauses,
                }
            },
        }
        if es_filter:
            body["query"]["bool"]["filter"] = es_filter

        try:
            resp = await self.es.search(index=self.index_name, body=body, source=True)
        except Exception:
            return []

        return self._parse_hits(resp, score_field="_score")

    # ------------------------------------------------------------------
    # Reciprocal Rank Fusion
    # ------------------------------------------------------------------

    @staticmethod
    def _rrf_fuse(dense: list[dict], sparse: list[dict], top_k: int) -> list[dict]:
        """Fuse two ranked lists using the RRF formula: score = sum(1.0 / (60 + rank_i))."""
        rrf_scores: dict[str, float] = {}
        doc_map: dict[str, dict] = {}

        for rank, doc in enumerate(dense):
            doc_id = doc.get("_id", f"dense_{rank}")
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (60 + rank + 1)
            if doc_id not in doc_map:
                doc_map[doc_id] = doc

        for rank, doc in enumerate(sparse):
            doc_id = doc.get("_id", f"sparse_{rank}")
            rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (60 + rank + 1)
            if doc_id not in doc_map:
                doc_map[doc_id] = doc

        # Sort by RRF score descending
        sorted_ids = sorted(rrf_scores, key=rrf_scores.get, reverse=True)
        fused = []
        for doc_id in sorted_ids[:top_k]:
            doc = doc_map[doc_id]
            fused.append({
                "chunk_text": doc.get("chunk_text", ""),
                "metadata": doc.get("metadata", {}),
                "score": round(rrf_scores[doc_id], 6),
            })
        return fused

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _build_filter(filters: dict | None) -> list[dict] | None:
        """Convert user-supplied filters to ES term/terms filters."""
        if not filters:
            return None
        es_filter = []
        for field, value in filters.items():
            if isinstance(value, list):
                es_filter.append({"terms": {field: value}})
            else:
                es_filter.append({"term": {field: value}})
        return es_filter if es_filter else None

    @staticmethod
    def _parse_hits(response: dict, score_field: str) -> list[dict]:
        """Parse raw ES search response into a list of result dicts."""
        hits = response.get("hits", {}).get("hits", [])
        results = []
        for hit in hits:
            source: dict = hit.get("_source", {})
            score = hit.get(score_field, 0.0) or 0.0

            chunk_text = source.get("chunk_text", "")
            metadata = {
                k: v
                for k, v in source.items()
                if k not in ("chunk_text", "chunk_vector")
            }

            results.append({
                "_id": hit.get("_id", ""),
                "chunk_text": chunk_text,
                "metadata": metadata,
                "score": score,
            })

        return results
