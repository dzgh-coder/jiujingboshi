import json
from redis.asyncio import Redis
from backend.core.config import get_settings

settings = get_settings()


class FAQInterceptor:
    """FAQ 语义缓存：通过向量相似度匹配已缓存的高频问题"""

    def __init__(self, redis: Redis):
        self.redis = redis

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    async def check(self, query_vector: list[float]) -> dict | None:
        """在 Redis 中搜索语义相似的问题，命中则返回缓存答案"""
        keys = await self.redis.keys(f"{settings.redis_faq_index}:*")
        best_score = 0.0
        best_data = None

        for key in keys:
            raw = await self.redis.get(key)
            if not raw:
                continue
            entry = json.loads(raw)
            stored_vector = entry.get("vector", [])
            if not stored_vector:
                continue
            sim = self._cosine_similarity(query_vector, stored_vector)
            if sim > best_score:
                best_score = sim
                best_data = entry

        if best_score >= settings.faq_similarity_threshold and best_data:
            best_data["score"] = best_score
            return best_data
        return None

    async def store(self, query_vector: list[float], answer: str, sources: list[dict]) -> None:
        """将问答对缓存到 Redis"""
        import uuid
        key = f"{settings.redis_faq_index}:{uuid.uuid4().hex[:12]}"
        entry = {
            "vector": query_vector,
            "answer": answer,
            "sources": sources,
            "hit_count": 1,
        }
        await self.redis.set(key, json.dumps(entry, ensure_ascii=False))
