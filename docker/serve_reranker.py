# ============================================================================
# 模块: docker/serve_reranker.py — BGE-Reranker-v2-m3 HTTP 服务
# ============================================================================
# 【功能】将 BGE-Reranker-v2-m3 交叉编码器模型包装为 HTTP API 服务。
#         接收 (query, passages) → 计算相关性分数 → 返回排序结果。
#
# 【原理】FlagEmbedding 库:
#   FlagReranker("BAAI/bge-reranker-v2-m3", use_fp16=True):
#     - BAAI/bge-reranker-v2-m3: HuggingFace 上的模型 ID
#     - use_fp16=True: 半精度推理 (节省显存，几乎不影响精度)
#     - compute_score(pairs, normalize=True):
#         输入: [(query, passage1), (query, passage2), ...]
#         输出: [0.95, 0.03, 0.72, ...] (归一化后 0-1 的相关性分数)
#         内部: 每个 (query, passage) 拼接为 [CLS] query [SEP] passage → BERT → logit
#
# 【Docker 部署】docker/Dockerfile.reranker 基于 Python 3.11 镜像
#   启动: uvicorn serve_reranker:app --host 0.0.0.0 --port 8090
#
# 【引用】被 pipelines/query/reranker.py 通过 HTTP POST /rerank 调用
# ============================================================================

import os
from fastapi import FastAPI
from pydantic import BaseModel
from FlagEmbedding import FlagReranker

app = FastAPI()

# 加载 BGE-Reranker-v2-m3 模型 (首次启动时下载，之后缓存)
reranker = FlagReranker("BAAI/bge-reranker-v2-m3", use_fp16=True)


class RerankRequest(BaseModel):
    """ReRank 请求体"""
    query: str
    passages: list[str]
    top_k: int = 5


class RerankResponse(BaseModel):
    """ReRank 响应体 — results 按 score 降序排列"""
    results: list[dict]  # [{"index": int, "score": float}, ...]


@app.post("/rerank", response_model=RerankResponse)
def rerank(req: RerankRequest):
    """对 passages 重排，返回 top_k 结果

    【算法】
      1. 构建 (query, passage_i) 对列表
      2. FlagReranker.compute_score() 批量计算相关性分数
      3. 按分数降序排列
      4. 截取 top_k
    """
    pairs = [[req.query, p] for p in req.passages]
    scores = reranker.compute_score(pairs, normalize=True)
    ranked = sorted(
        [{"index": i, "score": float(s)} for i, s in enumerate(scores)],
        key=lambda x: x["score"], reverse=True,
    )[:req.top_k]
    return RerankResponse(results=ranked)


@app.get("/health")
def health():
    """健康检查 — 确认模型加载正常"""
    return {"status": "ok", "model": "BAAI/bge-reranker-v2-m3"}
