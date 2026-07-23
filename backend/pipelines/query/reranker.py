"""Reranker Service: cross-encoder re-ranking via BGE-Reranker-v2-m3 HTTP service.

Sends (query, passages) pairs to a local reranker endpoint and returns
relevance scores for each passage.
"""

import httpx

from backend.core.config import get_settings


class RerankerService:
    """Re-rank candidate passages using a cross-encoder model served via HTTP."""

    def __init__(self, timeout: float = 30.0):
        self.client = httpx.AsyncClient(timeout=timeout)
        self.reranker_url = get_settings().reranker_url

    async def rerank(
        self,
        query: str,
        passages: list[str],
        top_k: int = 5,
    ) -> list[dict]:
        """Re-rank passages and return the top_k most relevant.

        Each result dict: {"index": int, "score": float}  (sorted by score desc)
        """
        if not passages:
            return []

        payload = {
            "query": query,
            "passages": passages,
        }

        try:
            response = await self.client.post(self.reranker_url, json=payload)
            response.raise_for_status()
            data = response.json()
        except Exception:
            # Fallback: return passages in original order with placeholder scores
            return [
                {"index": i, "score": 1.0 - i * 0.01}
                for i in range(min(len(passages), top_k))
            ]

        # Parse response — expected format: [{"index": 0, "score": 0.95}, ...]
        # or {"results": [...]}
        results = data if isinstance(data, list) else data.get("results", data.get("data", []))
        # Sort by score descending
        sorted_results = sorted(results, key=lambda r: r.get("score", 0.0), reverse=True)
        return sorted_results[:top_k]

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self.client.aclose()
