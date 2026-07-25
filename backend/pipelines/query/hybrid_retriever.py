# ============================================================================
# 模块: query/hybrid_retriever.py — ES 混合检索 (kNN + BM25 + RRF)
# ============================================================================
# 【功能】同时执行向量语义检索和关键词全文检索，用 RRF 算法融合排名。
#         这是酒经博士 RAG 最核心的检索组件。
#
# 【原理】
# 1. Dense Retrieval (kNN — k-Nearest Neighbors):
#    用户查询 → Embedding (1024d) → 在 ES dense_vector 字段上做 kNN 搜索
#    → 返回余弦相似度最高的 K 个文档。
#    擅长: 语义匹配 (如 "微醺" 匹配到 "低度酒")
#    HNSW 算法: ES 内部用 HNSW (Hierarchical Navigable Small World) 图索引加速 kNN
#
# 2. Sparse Retrieval (BM25):
#    用户查询 → 分词 → 在 chunk_text 上做 multi_match 全文搜索
#    → 返回 BM25 (TF-IDF 升级版) 分数最高的 K 个文档。
#    擅长: 精确关键词匹配 (如 "茅台 12987 工艺")
#
# 3. RRF (Reciprocal Rank Fusion):
#    公式: RRF_score = Σ 1/(60 + rank_i)
#    将两路排名的倒数加权求和 (k=60 是经验常数)。
#    优势: 无需调参，对排名列表大小不敏感，两路结果天然平衡。
#
# 【为什么用 ES 做双路检索而不分别用 Chroma+ES?】
#   ES 8.x 原生支持 dense_vector kNN → 一个引擎解决，降低运维复杂度。
#
# 【引用】被 pipelines/query/pipeline.py 的 Step 3 调用
# ============================================================================

import asyncio

from elasticsearch import AsyncElasticsearch

from backend.core.config import get_settings

settings = get_settings()


class HybridRetriever:
    """混合检索器: dense (kNN) + sparse (BM25) → RRF 融合

    【执行模式】asyncio.gather() 并发执行两路检索:
      - dense_search 和 sparse_search 同时发起 (无先后依赖)
      - 等两路都返回后再进行 RRF 融合
      - 总耗时 ≈ max(dense耗时, sparse耗时) 而非两者之和
    """

    def __init__(self, es: AsyncElasticsearch):
        self.es = es
        self.index_name = settings.es_index_chunks

    async def retrieve(
        self, query: str, query_vector: list[float],
        filters: dict | None = None, top_k: int = 10,
    ) -> list[dict]:
        """执行 dense + sparse 检索，RRF 融合，返回 top_k 结果

        返回格式: [{"chunk_text": str, "metadata": dict, "score": float}, ...]
        """
        # 并发执行两路检索
        dense_results, sparse_results = await asyncio.gather(
            self._dense_search(query_vector, filters, top_k),
            self._sparse_search(query, filters, top_k),
        )

        fused = self._rrf_fuse(dense_results, sparse_results, top_k)
        return fused

    # ====================================================================
    # Dense 检索 — ES kNN 向量搜索
    # ====================================================================

    async def _dense_search(
        self, query_vector: list[float], filters: dict | None, top_k: int,
    ) -> list[dict]:
        """ES kNN 检索 — 在 chunk_vector 字段上搜索最近的 top_k 个向量

        【ES kNN query】ES 8.x 支持的语法:
          knn: {field, query_vector, k, num_candidates}
          num_candidates: 从索引中检索的候选数 (大于 k，提高召回率)
        """
        knn_query = {
            "field": "chunk_vector",
            "query_vector": query_vector,
            "k": top_k,
            "num_candidates": max(top_k * 2, 20),  # 至少 20 个候选
        }

        es_filter = self._build_filter(filters)

        body: dict = {"knn": knn_query, "size": top_k}
        if es_filter:
            body["knn"]["filter"] = es_filter  # ES 8.x 支持 kNN + filter

        try:
            resp = await self.es.search(index=self.index_name, body=body, source=True)
        except Exception:
            return []

        return self._parse_hits(resp, score_field="_score")

    # ====================================================================
    # Sparse 检索 — ES BM25 全文搜索
    # ====================================================================

    async def _sparse_search(
        self, query: str, filters: dict | None, top_k: int,
    ) -> list[dict]:
        """ES BM25 检索 — multi_match 在 chunk_text 上搜索

        【BM25 原理】BM25 是 TF-IDF 的概率论升级版:
          - 词频 (TF): 归一化处理，避免长文档偏向
          - 逆文档频率 (IDF): 稀有词权重更高
          - 文档长度归一化: 长文档不会仅因为长度获得更高分
          best_fields: 从多个字段中选最佳匹配的那个 (而非把多字段分加起来)
        """
        must_clauses = [
            {"multi_match": {"query": query, "fields": ["chunk_text"], "type": "best_fields"}}
        ]

        es_filter = self._build_filter(filters)
        body: dict = {
            "size": top_k,
            "query": {
                "bool": {
                    "must": must_clauses,      # 必须匹配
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

    # ====================================================================
    # RRF (Reciprocal Rank Fusion) — 融合两路排名
    # ====================================================================

    @staticmethod
    def _rrf_fuse(dense: list[dict], sparse: list[dict], top_k: int) -> list[dict]:
        """RRF 排名融合

        【公式】RRF_score(d) = Σ 1/(k + rank_i(d))
          k=60 (经验常数，行业标准)
          一个文档在两路中都排第一 → RRF = 1/61 + 1/61 = 0.033
          一个文档仅在 dense 排第一 → RRF = 1/61 = 0.016

        【为什么 k=60】
          - 太小: 排名差异影响太大 (如 rank1 vs rank10: 1/1 vs 1/10 = 10x)
          - 太大: 排名差异影响太小 (如 1/1000 vs 1/1010 ≈ 相同)
          - 60 是 Cormack 等人研究中最优的经验值
        """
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

        # 按 RRF 分数降序排列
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

    # ====================================================================
    # 辅助方法
    # ====================================================================

    @staticmethod
    def _build_filter(filters: dict | None) -> list[dict] | None:
        """将用户筛选条件转为 ES term/terms 过滤"""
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
        """解析 ES 原始响应 → 标准化的结果列表

        将 chunk_text 单独提取，其余 _source 字段归入 metadata。
        这样下游组件可以统一通过 metadata 访问所有元数据字段。
        """
        hits = response.get("hits", {}).get("hits", [])
        results = []
        for hit in hits:
            source: dict = hit.get("_source", {})
            score = hit.get(score_field, 0.0) or 0.0

            chunk_text = source.get("chunk_text", "")
            metadata = {
                k: v
                for k, v in source.items()
                if k not in ("chunk_text", "chunk_vector")  # 向量不传给下游 (占用大且无用处)
            }

            results.append({
                "_id": hit.get("_id", ""),
                "chunk_text": chunk_text,
                "metadata": metadata,
                "score": score,
            })

        return results
