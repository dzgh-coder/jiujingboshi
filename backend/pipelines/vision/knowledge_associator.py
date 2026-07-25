# ============================================================================
# 模块: vision/knowledge_associator.py — 识别结果关联知识库
# ============================================================================
# 【功能】将图像识别到的实体 (品牌/酒种/产地/工具) 在 ES 知识库中搜索，
#         为每个实体附加相关的知识块链接。
#
# 【原理】视觉识别的实体 (如 "茅台") → ES BM25 全文搜索 → 返回相关 chunk
#         用户点开实体可以看到相关知识 (如茅台的详细酿造工艺)
#         这是把"看"和"学"连接起来的桥梁。
#
# 【引文】被 pipelines/vision/pipeline.py 的 Step 3 调用
# ============================================================================

from elasticsearch import AsyncElasticsearch

from backend.core.config import get_settings
from backend.core.dependencies import get_es

settings = get_settings()


class KnowledgeAssociator:
    """视觉实体 → ES 知识库关联器"""

    def __init__(self, es: AsyncElasticsearch | None = None) -> None:
        self._es = es

    async def associate(self, entities: list[dict]) -> list[dict]:
        """为每个识别到的实体在 ES 中搜索相关知识

        【搜索策略】BM25 match 在 chunk_text 上搜索实体名称。
          返回 top 3 相关 chunk 作为 knowledge_links。

        【容错】ES 不可达时 → knowledge_links = [] (不影响主流程)
        """
        es = self._es or await get_es()

        for entity in entities:
            name = (
                entity.get("name") or entity.get("brand")
                or entity.get("entity") or ""
            )
            if not name:
                entity["knowledge_links"] = []
                continue

            es_query: dict = {
                "query": {"match": {"chunk_text": name}},
                "size": 3,
                "_source": ["chunk_text", "document_id", "section_path",
                           "alcohol_type", "category"],
            }

            try:
                result = await es.search(index=settings.es_index_chunks, body=es_query)
                hits = result["hits"]["hits"]
                entity["knowledge_links"] = [
                    {
                        "chunk_text": hit["_source"].get("chunk_text", "")[:200],
                        "document_id": hit["_source"].get("document_id", ""),
                        "section_path": hit["_source"].get("section_path", ""),
                        "alcohol_type": hit["_source"].get("alcohol_type", ""),
                        "category": hit["_source"].get("category", ""),
                        "score": hit["_score"],
                    }
                    for hit in hits
                ]
            except Exception:
                entity["knowledge_links"] = []

        return entities
