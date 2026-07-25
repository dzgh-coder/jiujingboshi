# ============================================================================
# 模块: ingest/embedder.py — 向量嵌入 + ES 索引写入
# ============================================================================
# 【功能】用 Qwen text-embedding-v3 将文本块向量化，写入 Elasticsearch。
#         同时写入文档摘要到单独的索引。
#
# 【原理】
# 1. 嵌入 (Embedding): 文本 → 1024 维浮点数向量
#    用 DashScopeEmbeddings 调用阿里云 API 批量嵌入。
#    aembed_documents() 是异步批量方法，一次可以嵌入多个文本。
#
# 2. 两个 ES 索引:
#    - jjb_chunks: 逐块存储 (chunk_text + chunk_vector + metadata)
#                  用于检索时做 kNN 搜索
#    - jjb_documents: 逐文档存储 (title + summary + summary_vector + metadata)
#                     用于文档级别的索引和搜索
#
# 3. dense_vector 索引:
#    ES 8.x 用 HNSW 图构建向量索引 (默认算法)。
#    dims=1024: 向量长度 (由 embedding 模型决定)
#    similarity=cosine: 余弦相似度作为距离度量
#
# 【引用】被 pipelines/ingest/pipeline.py 的 Step 6 调用
#         被 seed_data/seed_loader.py 间接调用
# ============================================================================

from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import uuid4

from elasticsearch import AsyncElasticsearch

from backend.core.config import get_settings

try:
    from langchain_community.embeddings import DashScopeEmbeddings
except ImportError:
    DashScopeEmbeddings = None

logger = logging.getLogger(__name__)
settings = get_settings()

QWEN_EMBEDDING_DIM = 1024  # text-embedding-v3 输出维度


class ESIndexWriter:
    """将嵌入向量写入 Elasticsearch"""

    def __init__(self, es: AsyncElasticsearch) -> None:
        self.es = es

    async def _ensure_indices(self) -> None:
        """创建 ES 索引 (如果不存在) — 冗余保底

        与 core/es_setup.py 重复实现，确保即使 es_setup 未运行也能正常工作。
        生产环境应统一为一个来源。
        """
        chunks_exists = await self.es.indices.exists(index=settings.es_index_chunks)
        if not chunks_exists:
            await self.es.indices.create(
                index=settings.es_index_chunks,
                body={
                    "mappings": {
                        "properties": {
                            "chunk_text": {"type": "text", "analyzer": "standard"},
                            "chunk_vector": {"type": "dense_vector", "dims": QWEN_EMBEDDING_DIM, "index": True, "similarity": "cosine"},
                            "document_id": {"type": "keyword"}, "section_path": {"type": "keyword"},
                            "alcohol_type": {"type": "keyword"}, "category": {"type": "keyword"},
                            "keywords": {"type": "keyword"}, "source_type": {"type": "keyword"},
                            "status": {"type": "keyword"},
                            "prev_chunk_id": {"type": "keyword"}, "next_chunk_id": {"type": "keyword"},
                            "chunk_index": {"type": "integer"}, "created_at": {"type": "date"},
                        }
                    }
                },
            )

        docs_exists = await self.es.indices.exists(index=settings.es_index_documents)
        if not docs_exists:
            await self.es.indices.create(
                index=settings.es_index_documents,
                body={
                    "mappings": {
                        "properties": {
                            "title": {"type": "text", "analyzer": "standard"},
                            "summary": {"type": "text", "analyzer": "standard"},
                            "summary_vector": {"type": "dense_vector", "dims": QWEN_EMBEDDING_DIM, "index": True, "similarity": "cosine"},
                            "author": {"type": "keyword"}, "year": {"type": "integer"},
                            "alcohol_type": {"type": "keyword"}, "category": {"type": "keyword"},
                            "keywords": {"type": "keyword"}, "source_type": {"type": "keyword"},
                            "source_url": {"type": "keyword"}, "chunk_count": {"type": "integer"},
                            "status": {"type": "keyword"}, "created_at": {"type": "date"},
                        }
                    }
                },
            )

    async def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        """批量嵌入文本 → 1024 维向量列表"""
        if DashScopeEmbeddings is None:
            raise ImportError("langchain_community.embeddings.DashScopeEmbeddings is not installed")

        embedder = DashScopeEmbeddings(
            model=settings.qwen_embedding_model,
            dashscope_api_key=settings.qwen_api_key,
        )
        return await embedder.aembed_documents(texts)

    # ------------------------------------------------------------------
    # 块级索引
    # ------------------------------------------------------------------

    async def embed_and_index_chunks(self, chunks: list[tuple[str, dict]]) -> list[str]:
        """将 enriched_chunks 批量嵌入并写入 ES jjb_chunks

        参数:
            chunks: [(enriched_text, metadata_dict), ...]
        返回:
            写入的 ES _id 列表
        """
        await self._ensure_indices()
        if not chunks:
            return []

        texts = [c[0] for c in chunks]
        metadatas = [c[1] for c in chunks]
        vectors = await self._embed_texts(texts)

        es_ids: list[str] = []
        for i, (text, meta, vec) in enumerate(zip(texts, metadatas, vectors)):
            doc_id = meta.get("chunk_id", uuid4().hex)
            body = {
                "chunk_text": text,
                "chunk_vector": vec,
                "document_id": meta.get("document_id", ""),
                "section_path": meta.get("section_path", ""),
                "alcohol_type": meta.get("alcohol_type", ""),
                "category": meta.get("category", ""),
                "keywords": meta.get("keywords", []),
                "source_type": meta.get("source_type", ""),
                "status": meta.get("status", "pending_review"),
                "prev_chunk_id": meta.get("prev_chunk_id"),
                "next_chunk_id": meta.get("next_chunk_id"),
                "chunk_index": meta.get("chunk_index", i),
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
            await self.es.index(index=settings.es_index_chunks, id=doc_id, body=body)
            es_ids.append(doc_id)

        logger.info("Indexed %d chunks into %r", len(es_ids), settings.es_index_chunks)
        return es_ids

    # ------------------------------------------------------------------
    # 文档级索引
    # ------------------------------------------------------------------

    async def index_document_summary(
        self, doc_id: str, title: str, summary: str, metadata: dict,
    ) -> str:
        """将文档摘要嵌入并写入 ES jjb_documents"""
        await self._ensure_indices()

        vectors = await self._embed_texts([summary])
        summary_vec = vectors[0]

        body = {
            "title": title, "summary": summary, "summary_vector": summary_vec,
            "author": metadata.get("author", ""), "year": metadata.get("year"),
            "alcohol_type": metadata.get("alcohol_type", ""),
            "category": metadata.get("category", ""),
            "keywords": metadata.get("keywords", []),
            "source_type": metadata.get("source_type", ""),
            "source_url": metadata.get("source_url", ""),
            "chunk_count": metadata.get("chunk_count", 0),
            "status": metadata.get("status", "published"),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await self.es.index(index=settings.es_index_documents, id=doc_id, body=body)

        logger.info("Indexed document summary %r into %r", doc_id, settings.es_index_documents)
        return doc_id
