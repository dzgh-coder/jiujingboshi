"""Integration test fixtures: mock ES, Redis, and FastAPI TestClient."""
from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# =========================================================================
# Mock Elasticsearch
# =========================================================================

@pytest.fixture
def mock_es():
    """An AsyncMock that mimics AsyncElasticsearch with search + index APIs."""
    es = AsyncMock()
    es.search = AsyncMock(return_value={"hits": {"hits": []}})
    es.index = AsyncMock(return_value={"_id": "mock_id_001"})
    es.indices = AsyncMock()
    es.indices.exists = AsyncMock(return_value=True)
    es.indices.create = AsyncMock()
    es.close = AsyncMock()
    return es


@pytest.fixture
def mock_es_with_results():
    """An AsyncMock ES that returns 3 search hits."""
    es = AsyncMock()
    es.search = AsyncMock(
        return_value={
            "hits": {
                "hits": [
                    {
                        "_id": "c1",
                        "_score": 0.95,
                        "_source": {
                            "chunk_text": "茅台酒产于贵州仁怀茅台镇，是大曲酱香型白酒。",
                            "document_id": "doc_001",
                            "section_path": "第一章 > 茅台",
                            "alcohol_type": "baijiu",
                            "category": "brewing",
                        },
                    },
                    {
                        "_id": "c2",
                        "_score": 0.88,
                        "_source": {
                            "chunk_text": "茅台采用12987工艺：一年周期，两次投料，九次蒸煮，八次发酵，七次取酒。",
                            "document_id": "doc_001",
                            "section_path": "第一章 > 酿造工艺",
                            "alcohol_type": "baijiu",
                            "category": "brewing",
                        },
                    },
                    {
                        "_id": "c3",
                        "_score": 0.72,
                        "_source": {
                            "chunk_text": "赤水河流域是酱香型白酒的核心产区。",
                            "document_id": "doc_002",
                            "section_path": "第二章 > 产区",
                            "alcohol_type": "baijiu",
                            "category": "geography",
                        },
                    },
                ]
            }
        }
    )
    es.index = AsyncMock(return_value={"_id": "mock_id_001"})
    es.indices = AsyncMock()
    es.indices.exists = AsyncMock(return_value=True)
    es.indices.create = AsyncMock()
    es.close = AsyncMock()
    return es


# =========================================================================
# Mock Redis
# =========================================================================

@pytest.fixture
def mock_redis():
    """An AsyncMock that mimics redis.asyncio.Redis."""
    redis = AsyncMock()
    redis.keys = AsyncMock(return_value=[])
    redis.get = AsyncMock(return_value=None)
    redis.set = AsyncMock()
    redis.close = AsyncMock()
    return redis


@pytest.fixture
def mock_redis_with_faq_hit():
    """Mock Redis with a cached FAQ entry."""
    import json

    redis = AsyncMock()
    faq_entry = json.dumps(
        {
            "vector": [0.1] * 1024,
            "answer": "茅台酒产于贵州茅台镇，被称为国酒。",
            "sources": [{"index": 1, "label": "茅台介绍.md"}],
            "hit_count": 3,
        },
        ensure_ascii=False,
    )
    redis.keys = AsyncMock(return_value=[b"jjb_faq:abc123"])
    redis.get = AsyncMock(return_value=faq_entry)
    redis.set = AsyncMock()
    redis.close = AsyncMock()
    return redis


# =========================================================================
# FastAPI TestClient with overridden dependencies
# =========================================================================

@pytest.fixture
def test_app(mock_es, mock_redis):
    """Return a FastAPI app with mocked ES and Redis dependencies plus a /health endpoint."""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from backend.api.router import api_router
    from backend.core.dependencies import get_es, get_redis

    app = FastAPI(title="酒经博士-Test", version="1.0.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)

    # Override dependencies
    app.dependency_overrides[get_es] = lambda: mock_es
    app.dependency_overrides[get_redis] = lambda: mock_redis

    @app.get("/health")
    async def health_check():
        return {"status": "ok", "app": "酒经博士-Test"}

    return app


# =========================================================================
# Mock authentication and database
# =========================================================================

@pytest.fixture
def auth_headers():
    """Return auth headers with a valid JWT for testing."""
    from backend.core.security import create_access_token

    token = create_access_token({"sub": "test-user-001"})
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def mock_user():
    """A mock User object for dependency override."""
    user = MagicMock()
    user.id = "test-user-001"
    user.username = "test_user"
    user.role = MagicMock(value="user")
    return user


@pytest.fixture
def mock_db_session():
    """A mock AsyncSession for dependency override."""
    db = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    return db


# =========================================================================
# Patch helper for LLM enricher (avoids real API calls in integration tests)
# =========================================================================

@pytest.fixture
def patch_llm_enricher():
    """Patch LLMContextEnricher.enrich to return a placeholder text.

    Use this in integration tests that exercise the full ingest pipeline
    to avoid real LLM API calls when the EnricherRouter selects the LLM path.
    """
    async def _mock_enrich(self, chunk, doc_tree, doc_metadata):
        return f"[上下文]\n这是一段模拟的上下文前缀（测试用）。\n\n{chunk.text}"

    from backend.pipelines.ingest.context_enricher import LLMContextEnricher
    return patch.object(LLMContextEnricher, "enrich", _mock_enrich)
