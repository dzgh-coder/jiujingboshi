# ============================================================================
# 模块: query/faq_interceptor.py — FAQ 语义缓存拦截器
# ============================================================================
# 【功能】在 Redis 中缓存高频问答对，命中则跳过完整 RAG 流程。
#
# 【原理】语义缓存 (Semantic Cache) vs 精确缓存:
#   - 精确缓存: 只有完全相同的查询才命中 (如 "茅台是什么香型？" = "茅台是什么香型？")
#   - 语义缓存: 语义相似的查询也命中 ("茅台是哪种香型？" ≈ "茅台是什么香型？")
#   本系统对查询向量做余弦相似度匹配 (threshold=0.95)，相同含义的不同表述也能命中。
#
# 【余弦相似度 (Cosine Similarity)】
#   公式: cos(a,b) = (a·b) / (|a|×|b|)
#   值域: [-1, 1]，1 表示方向完全相同 (语义最相似)
#   这里复用查询嵌入向量 (1024维)，用纯 Python 实现相似度计算。
#
# 【Redis 中的数据格式】
#   Key: jjb_faq:{uuid}
#   Value: {"vector": [...], "answer": "...", "sources": [...], "hit_count": N}
#
# 【引用】被 pipelines/query/pipeline.py 的 Step 1 调用
#         被 pipelines/query/post_processor.py 的 cache_to_faq 调用
# ============================================================================

import json
from redis.asyncio import Redis
from backend.core.config import get_settings

settings = get_settings()


class FAQInterceptor:
    """FAQ 语义缓存: 通过向量相似度匹配已缓存的高频问题

    【局限性】
      - 线性扫描 (O(n)): 遍历 Redis 中所有 FAQ 键，计算余弦相似度
      - 生产环境应换成 Redis 向量搜索 (如 Redis Stack 的 VSS/FT.SEARCH)
      - 当前 N 较小 (<1000) 时线性扫描可行
    """

    def __init__(self, redis: Redis):
        self.redis = redis

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        """计算两个向量的余弦相似度

        【原理】纯 Python 实现 (不依赖 numpy):
          点积 (dot product): sum(ai * bi)
          范数 (norm): sqrt(sum(ai^2))
          余弦 = 点积 / (|a| × |b|)
        """
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)

    async def check(self, query_vector: list[float]) -> dict | None:
        """在 Redis 中搜索语义相似的问题

        【流程】
          1. KEYS jjb_faq:* → 获取所有 FAQ 键
          2. 逐个 GET → 解析 JSON → 取存储的向量
          3. 计算余弦相似度 → 取最高分
          4. 最高分 ≥ threshold (0.95) → 返回缓存条目

        返回:
            命中则返回 {vector, answer, sources, hit_count, score}
            未命中返回 None
        """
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
        """将问答对缓存到 Redis

        【时机】在每次 RAG pipeline 成功完成后异步调用。
        【过期策略】当前无 TTL — 生产环境应加 LRU/过期时间。
        """
        import uuid
        key = f"{settings.redis_faq_index}:{uuid.uuid4().hex[:12]}"
        entry = {
            "vector": query_vector,
            "answer": answer,
            "sources": sources,
            "hit_count": 1,
        }
        await self.redis.set(key, json.dumps(entry, ensure_ascii=False))
