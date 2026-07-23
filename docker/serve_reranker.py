"""BGE-Reranker-v2-m3 HTTP 服务"""
import os
from fastapi import FastAPI
from pydantic import BaseModel
from FlagEmbedding import FlagReranker

app = FastAPI()
reranker = FlagReranker("BAAI/bge-reranker-v2-m3", use_fp16=True)


class RerankRequest(BaseModel):
    query: str
    passages: list[str]
    top_k: int = 5


class RerankResponse(BaseModel):
    results: list[dict]  # [{"index": int, "score": float}, ...]


@app.post("/rerank", response_model=RerankResponse)
def rerank(req: RerankRequest):
    pairs = [[req.query, p] for p in req.passages]
    scores = reranker.compute_score(pairs, normalize=True)
    ranked = sorted(
        [{"index": i, "score": float(s)} for i, s in enumerate(scores)],
        key=lambda x: x["score"],
        reverse=True,
    )[:req.top_k]
    return RerankResponse(results=ranked)


@app.get("/health")
def health():
    return {"status": "ok", "model": "BAAI/bge-reranker-v2-m3"}
