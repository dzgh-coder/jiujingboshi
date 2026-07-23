from elasticsearch import AsyncElasticsearch
from backend.core.config import get_settings

settings = get_settings()

CHUNKS_INDEX_MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "chunk_text": {"type": "text", "analyzer": "standard"},
            "chunk_vector": {
                "type": "dense_vector",
                "dims": 1024,
                "index": True,
                "similarity": "cosine",
            },
            "document_id": {"type": "keyword"},
            "chunk_index": {"type": "integer"},
            "section_path": {"type": "keyword"},
            "alcohol_type": {"type": "keyword"},
            "category": {"type": "keyword"},
            "keywords": {"type": "keyword"},
            "source_type": {"type": "keyword"},
            "status": {"type": "keyword"},
            "prev_chunk_id": {"type": "keyword"},
            "next_chunk_id": {"type": "keyword"},
        }
    },
}

DOCUMENTS_INDEX_MAPPING = {
    "settings": {"number_of_shards": 1, "number_of_replicas": 0},
    "mappings": {
        "properties": {
            "title": {"type": "text", "analyzer": "standard"},
            "author": {"type": "keyword"},
            "summary": {"type": "text"},
            "summary_vector": {
                "type": "dense_vector",
                "dims": 1024,
                "index": True,
                "similarity": "cosine",
            },
            "alcohol_type": {"type": "keyword"},
            "category": {"type": "keyword"},
            "source_type": {"type": "keyword"},
            "chunk_count": {"type": "integer"},
            "status": {"type": "keyword"},
            "created_at": {"type": "date"},
        }
    },
}


async def create_es_indices(es: AsyncElasticsearch) -> None:
    """创建 ES 索引（如果不存在）"""
    for index_name, mapping in [
        (settings.es_index_chunks, CHUNKS_INDEX_MAPPING),
        (settings.es_index_documents, DOCUMENTS_INDEX_MAPPING),
    ]:
        exists = await es.indices.exists(index=index_name)
        if not exists:
            await es.indices.create(index=index_name, body=mapping)
