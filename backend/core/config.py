from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """应用全局配置，所有值从 .env 文件 / 环境变量读取"""

    # LLM
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    qwen_api_key: str = ""
    qwen_embedding_model: str = "text-embedding-v3"

    # Elasticsearch
    es_host: str = "http://localhost:9200"
    es_index_chunks: str = "jjb_chunks"
    es_index_documents: str = "jjb_documents"

    # PostgreSQL
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/jiujingboshi"

    # Redis
    redis_url: str = "redis://localhost:6379/0"
    redis_faq_index: str = "jjb_faq"
    faq_similarity_threshold: float = 0.95

    # JWT
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # ReRanker
    reranker_url: str = "http://localhost:8090/rerank"

    # App
    app_name: str = "酒经博士"
    debug: bool = True
    chunk_size: int = 800
    chunk_overlap: int = 100
    context_max_tokens: int = 4000
    context_enricher_threshold: float = 70.0

    # Health reminder triggers
    high_abv_threshold: float = 40.0  # v/v %
    high_abv_consecutive: int = 3
    binge_keywords: list[str] = ["喝醉", "醉酒", "拼酒", "灌酒", "酗酒"]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


@lru_cache()
def get_settings() -> Settings:
    return Settings()
