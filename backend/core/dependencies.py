from elasticsearch import AsyncElasticsearch
from redis.asyncio import Redis
from backend.core.config import get_settings

settings = get_settings()
_es_client: AsyncElasticsearch | None = None
_redis_client: Redis | None = None


async def get_es() -> AsyncElasticsearch:
    global _es_client
    if _es_client is None:
        _es_client = AsyncElasticsearch(settings.es_host)
    return _es_client


async def get_redis() -> Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client
