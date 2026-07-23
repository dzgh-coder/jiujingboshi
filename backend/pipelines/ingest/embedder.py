"""ES index writer — embeds chunks using Qwen and indexes into Elasticsearch.

Two indices:
- ``jjb_chunks`` (configurable via ``es_index_chunks``): chunk-level vectors + metadata
- ``jjb_documents`` (configurable via ``es_index_documents``): document-level summary vectors
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from uuid import uuid4

from elasticsearch import AsyncElasticsearch

from backend.core.config import get_settings

# Lazy import guard for TongyiEmbeddings (may not be installed in test envs)
try:
    from langchain_community.embeddings import TongyiEmbeddings
except ImportError:  # pragma: no cover
    TongyiEmbeddings = None

logger = logging.getLogger(__name__)
settings = get_settings()

# Embedding dimension for Qwen text-embedding-v3
QWEN_EMBEDDING_DIM = 1024


class ESIndexWriter:
    """Writes embedded chunks and document summaries to Elasticsearch."""

    def __init__(self, es: AsyncElasticsearch) -> None:
        self.es = es

    async def _ensure_indices(self) -> None:
        """Create indices with appropriate mappings if they do not exist."""
        # -- Chunks index mapping --
        chunks_exists = await self.es.indices.exists(index=settings.es_index_chunks)
        if not chunks_exists:
            await self.es.indices.create(
                index=settings.es_index_chunks,
                body={
                    "mappings": {
                        "properties": {
                            "chunk_text": {"type": "text", "analyzer": "standard"},
                            "chunk_vector": {
                                "type": "dense_vector",
                                "dims": QWEN_EMBEDDING_DIM,
                                "index": True,
                                "similarity": "cosine",
                            },
                            "document_id": {"type": "keyword"},
                            "section_path": {"type": "keyword"},
                            "alcohol_type": {"type": "keyword"},
                            "category": {"type": "keyword"},
                            "keywords": {"type": "keyword"},
                            "source_type": {"type": "keyword"},
                            "status": {"type": "keyword"},
                            "prev_chunk_id": {"type": "keyword"},
                            "next_chunk_id": {"type": "keyword"},
                            "chunk_index": {"type": "integer"},
                            "created_at": {"type": "date"},
                        }
                    }
                },
            )
            logger.info("Created ES index %r", settings.es_index_chunks)

        # -- Documents index mapping --
        docs_exists = await self.es.indices.exists(index=settings.es_index_documents)
        if not docs_exists:
            await self.es.indices.create(
                index=settings.es_index_documents,
                body={
                    "mappings": {
                        "properties": {
                            "title": {"type": "text", "analyzer": "standard"},
                            "summary": {"type": "text", "analyzer": "standard"},
                            "summary_vector": {
                                "type": "dense_vector",
                                "dims": QWEN_EMBEDDING_DIM,
                                "index": True,
                                "similarity": "cosine",
                            },
                            "author": {"type": "keyword"},
                            "year": {"type": "integer"},
                            "alcohol_type": {"type": "keyword"},
                            "category": {"type": "keyword"},
                            "keywords": {"type": "keyword"},
                            "source_type": {"type": "keyword"},
                            "source_url": {"type": "keyword"},
                            "chunk_count": {"type": "integer"},
                            "status": {"type": "keyword"},
                            "created_at": {"type": "date"},
                        }
                    }
                },
            )
            logger.info("Created ES index %r", settings.es_index_documents)

    async def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Batch-embed *texts* using Qwen text-embedding-v3."""
        if TongyiEmbeddings is None:
            raise ImportError(
                "langchain_community.embeddings.TongyiEmbeddings is not installed"
            )

        embedder = TongyiEmbeddings(
            model=settings.qwen_embedding_model,
            dashscope_api_key=settings.qwen_api_key,
        )
        # TongyiEmbeddings.embed_documents returns list[list[float]]
        return await embedder.aembed_documents(texts)

    # ------------------------------------------------------------------
    # Chunk-level indexing
    # ------------------------------------------------------------------

    async def embed_and_index_chunks(
        self, chunks: list[tuple[str, dict]]
    ) -> list[str]:
        """Embed chunk texts and index into the chunks ES index.

        Parameters
        ----------
        chunks:
            List of ``(enriched_text, metadata_dict)`` pairs.  Each
            *enriched_text* has already been through context enrichment.

        Returns
        -------
        list[str]
            Elasticsearch document ``_id`` values for each indexed chunk.
        """
        await self._ensure_indices()

        if not chunks:
            return []

        texts = [c[0] for c in chunks]
        metadatas = [c[1] for c in chunks]

        # Batch-embed all chunk texts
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
            await self.es.index(
                index=settings.es_index_chunks,
                id=doc_id,
                body=body,
            )
            es_ids.append(doc_id)

        logger.info("Indexed %d chunks into %r", len(es_ids), settings.es_index_chunks)
        return es_ids

    # ------------------------------------------------------------------
    # Document-level summary indexing
    # ------------------------------------------------------------------

    async def index_document_summary(
        self,
        doc_id: str,
        title: str,
        summary: str,
        metadata: dict,
    ) -> str:
        """Index a document-level summary into the documents ES index.

        Parameters
        ----------
        doc_id:
            Stable document ID.
        title:
            Document title.
        summary:
            A 2-3 sentence summary of the document.
        metadata:
            ``{author, year, alcohol_type, category, keywords, source_type, source_url}``

        Returns
        -------
        str
            The ES document ``_id``.
        """
        await self._ensure_indices()

        vectors = await self._embed_texts([summary])
        summary_vec = vectors[0]

        body = {
            "title": title,
            "summary": summary,
            "summary_vector": summary_vec,
            "author": metadata.get("author", ""),
            "year": metadata.get("year"),
            "alcohol_type": metadata.get("alcohol_type", ""),
            "category": metadata.get("category", ""),
            "keywords": metadata.get("keywords", []),
            "source_type": metadata.get("source_type", ""),
            "source_url": metadata.get("source_url", ""),
            "chunk_count": metadata.get("chunk_count", 0),
            "status": metadata.get("status", "published"),
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        await self.es.index(
            index=settings.es_index_documents,
            id=doc_id,
            body=body,
        )

        logger.info("Indexed document summary %r into %r", doc_id, settings.es_index_documents)
        return doc_id
