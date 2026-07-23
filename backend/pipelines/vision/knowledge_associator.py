"""KnowledgeAssociator: link recognition results to existing knowledge base via ES search."""

from elasticsearch import AsyncElasticsearch

from backend.core.config import get_settings
from backend.core.dependencies import get_es

settings = get_settings()


class KnowledgeAssociator:
    """Link recognition results to existing knowledge base via ES search.

    Takes a list of recognized entities (from the vision pipeline analysis)
    and searches the ES chunks index for related knowledge, enriching each
    entity with knowledge_links.
    """

    def __init__(self, es: AsyncElasticsearch | None = None) -> None:
        self._es = es

    async def associate(self, entities: list[dict]) -> list[dict]:
        """For each recognized entity, search ES for related knowledge.

        Each entity dict should have at least one of these keys for matching:
            - "name"
            - "brand"
            - "entity"

        The method adds a "knowledge_links" list to each entity containing
        up to 3 related chunks from the knowledge base.

        Args:
            entities: List of entity dicts from vision pipeline analysis.

        Returns:
            The same list of entities, each enriched with "knowledge_links".
        """
        es = self._es or await get_es()

        for entity in entities:
            name = (
                entity.get("name")
                or entity.get("brand")
                or entity.get("entity")
                or ""
            )
            if not name:
                entity["knowledge_links"] = []
                continue

            # BM25 full-text search in ES chunks index
            es_query: dict = {
                "query": {"match": {"chunk_text": name}},
                "size": 3,
                "_source": [
                    "chunk_text",
                    "document_id",
                    "section_path",
                    "alcohol_type",
                    "category",
                ],
            }

            try:
                result = await es.search(
                    index=settings.es_index_chunks, body=es_query
                )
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
