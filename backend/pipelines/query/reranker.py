# ============================================================================
# 模块: query/reranker.py — BGE-Reranker 交叉编码器精排
# ============================================================================
# 【功能】对混合检索召回的 top_k=10 文档用交叉编码器 (cross-encoder) 重排，
#         保留 top_k=5 给 LLM 生成。
#
# 【原理】
# Bi-Encoder vs Cross-Encoder:
#   Bi-Encoder (如 Embedding 模型):
#     - Query 和 Passage 独立编码 → 各自输出一个向量 → 计算余弦相似度
#     - 优势: Passage 向量可预计算+索引 → 极快 (毫秒级)
#     - 劣势: Query 和 Passage 没有交互 → 精度有限
#
#   Cross-Encoder (如 BGE-Reranker):
#     - Query 和 Passage 拼接成一对 → 联合编码 → 输出相关性分数
#     - 优势: Query-Passage 深度交互 → 精度更高
#     - 劣势: 每对都需要实时计算 → 慢 (秒级)
#
#   RAG 的"粗排→精排"模式: Bi-Encoder 粗排 (秒级召回1000+)
#                         → Cross-Encoder 精排 (在 top_k 上二次评分)
#
# 【为什么 Reranker 是独立 HTTP 服务】
#   - 交叉编码器模型较大 (~2GB)，适合 GPU 推理
#   - 独立服务便于资源隔离 (CPU 密集 vs I/O 密集)
#   - 可独立扩缩容 (如多个 Reranker 实例负载均衡)
#   - Docker 部署: docker/Dockerfile.reranker + serve_reranker.py
#
# 【降级策略】如果 Reranker 服务不可达 (网络/服务未启动):
#   → 返回原顺序 + 递减分数 (1.0 - i*0.01)
#   → 不影响核心 RAG 流程，只是结果排序不如启用 Reranker 时精确
#
# 【引用】被 pipelines/query/pipeline.py 的 Step 4 调用
# ============================================================================

import httpx

from backend.core.config import get_settings


class RerankerService:
    """交叉编码器重排服务 — 通过 HTTP 调用本地 BGE-Reranker-v2-m3"""

    def __init__(self, timeout: float = 30.0):
        self.client = httpx.AsyncClient(timeout=timeout)
        """httpx.AsyncClient — Python 异步 HTTP 客户端 (类似 requests 的 async 版)
           30 秒超时: 涵盖模型加载 (~5s 冷启动) + 推理 (~1-3s) + 余量"""
        self.reranker_url = get_settings().reranker_url

    async def rerank(
        self, query: str, passages: list[str], top_k: int = 5,
    ) -> list[dict]:
        """对 passages 重排，返回 top_k 个最相关的结果

        【请求格式】
          POST {reranker_url} {"query": "...", "passages": ["...", ...]}
        【响应格式】
          {"results": [{"index": 0, "score": 0.95}, ...]}

        【降级】异常时返回原顺序 + 递减分数 (不受 Reranker 状态影响)
        """
        if not passages:
            return []

        payload = {"query": query, "passages": passages}

        try:
            response = await self.client.post(self.reranker_url, json=payload)
            response.raise_for_status()  # 非 2xx 状态码 → 抛出异常
            data = response.json()
        except Exception:
            # ---- 降级: Reranker 不可用，用原顺序 + 递减分数 ----
            return [
                {"index": i, "score": 1.0 - i * 0.01}
                for i in range(min(len(passages), top_k))
            ]

        # 解析响应 (兼容多种格式: list 或 {results: [...]} 或 {data: [...]})
        results = data if isinstance(data, list) else data.get("results", data.get("data", []))
        sorted_results = sorted(results, key=lambda r: r.get("score", 0.0), reverse=True)
        return sorted_results[:top_k]

    async def close(self) -> None:
        """关闭 HTTP 客户端 — 释放连接池"""
        await self.client.aclose()
