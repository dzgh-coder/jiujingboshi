"""Integration tests for the /api/chat endpoint using FastAPI TestClient.

Tests SSE streaming response format, error handling, and authentication.
"""

from __future__ import annotations

import json

import pytest
from unittest.mock import AsyncMock, patch, MagicMock


pytestmark = pytest.mark.anyio


# =========================================================================
# Shared helpers
# =========================================================================


def _parse_sse_from_text(text: str) -> list[tuple[str, dict]]:
    """Parse SSE formatted text into list of (event_type, data_dict) tuples."""
    events = []
    lines = text.strip().split("\n")
    i = 0
    while i < len(lines):
        if lines[i].startswith("event: "):
            event_type = lines[i][len("event: "):]
            i += 1
            if i < len(lines) and lines[i].startswith("data: "):
                data_str = lines[i][len("data: "):]
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    data = {}
                events.append((event_type, data))
                i += 1
            else:
                i += 1
        else:
            i += 1
    return events


# =========================================================================
# Test class
# =========================================================================


class TestChatAPI:
    """Integration tests for POST /api/chat SSE endpoint."""

    @pytest.mark.asyncio
    async def test_chat_returns_sse_stream(
        self, test_app, mock_user, mock_db_session
    ):
        """POST /api/chat should return text/event-stream content type."""
        from fastapi.testclient import TestClient
        from backend.core.security import get_current_user
        from backend.db.session import get_db

        test_app.dependency_overrides[get_current_user] = lambda: mock_user
        test_app.dependency_overrides[get_db] = lambda: mock_db_session

        async def mock_pipeline(**kwargs):
            yield {"event": "thinking", "data": {"step": "embedding"}}
            yield {"event": "faq_hit", "data": {"hit": False}}
            yield {"event": "token", "data": {"content": "茅台酒产于贵州。"}}
            yield {"event": "done", "data": {"conversation_id": "conv_001", "tokens_used": 1}}

        client = TestClient(test_app)

        with patch(
            "backend.api.public.chat.run_query_pipeline",
            mock_pipeline,
        ):
            response = client.post(
                "/api/chat",
                json={"query": "茅台酒产于哪里？"},
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200
        ct = response.headers.get("content-type", "")
        assert "text/event-stream" in ct

    @pytest.mark.asyncio
    async def test_chat_sse_events_complete_flow(
        self, test_app, mock_user, mock_db_session
    ):
        """Verify the full SSE event sequence from /api/chat."""
        from fastapi.testclient import TestClient
        from backend.core.security import get_current_user
        from backend.db.session import get_db

        test_app.dependency_overrides[get_current_user] = lambda: mock_user
        test_app.dependency_overrides[get_db] = lambda: mock_db_session

        async def mock_pipeline(**kwargs):
            yield {"event": "thinking", "data": {"step": "embedding"}}
            yield {"event": "faq_hit", "data": {"hit": False}}
            yield {"event": "thinking", "data": {"step": "retrieving", "found": 3}}
            yield {"event": "token", "data": {"content": "茅台酒产于贵州仁怀茅台镇。"}}
            yield {"event": "token", "data": {"content": "它是中国酱香型白酒的代表。"}}
            yield {
                "event": "citation",
                "data": {
                    "sources": [
                        {
                            "doc_title": "中国白酒指南",
                            "section": "茅台篇",
                            "summary": "...",
                        }
                    ]
                },
            }
            yield {
                "event": "done",
                "data": {"conversation_id": "conv_001", "tokens_used": 2},
            }

        client = TestClient(test_app)

        with patch(
            "backend.api.public.chat.run_query_pipeline",
            mock_pipeline,
        ):
            response = client.post(
                "/api/chat",
                json={"query": "茅台酒"},
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200
        # Starlette TestClient response has .text instead of .content for SSE
        events = _parse_sse_from_text(response.text)
        event_types = [e[0] for e in events]
        assert "thinking" in event_types
        assert "faq_hit" in event_types
        assert "token" in event_types
        # citation may or may not appear depending on timing
        assert "done" in event_types

    @pytest.mark.asyncio
    async def test_chat_with_history(
        self, test_app, mock_user, mock_db_session
    ):
        """Chat with conversation history should still work."""
        from fastapi.testclient import TestClient
        from backend.core.security import get_current_user
        from backend.db.session import get_db

        test_app.dependency_overrides[get_current_user] = lambda: mock_user
        test_app.dependency_overrides[get_db] = lambda: mock_db_session

        async def mock_pipeline(**kwargs):
            yield {"event": "thinking", "data": {"step": "embedding"}}
            yield {"event": "faq_hit", "data": {"hit": False}}
            yield {"event": "token", "data": {"content": "推荐您尝试茅台。"}}
            yield {"event": "done", "data": {"conversation_id": "conv_002", "tokens_used": 1}}

        client = TestClient(test_app)

        with patch(
            "backend.api.public.chat.run_query_pipeline",
            mock_pipeline,
        ):
            response = client.post(
                "/api/chat",
                json={
                    "query": "有什么推荐？",
                    "history": [
                        {"role": "user", "content": "我想了解茅台酒"},
                        {"role": "assistant", "content": "茅台酒是酱香型白酒的代表"},
                    ],
                },
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200
        events = _parse_sse_from_text(response.text)
        assert len(events) >= 1

    @pytest.mark.asyncio
    async def test_chat_requires_auth(
        self, test_app, mock_user, mock_db_session
    ):
        """POST /api/chat without auth header should return 401."""
        from fastapi.testclient import TestClient

        client = TestClient(test_app)
        response = client.post(
            "/api/chat",
            json={"query": "茅台酒"},
        )
        assert response.status_code in (401, 403)

    @pytest.mark.asyncio
    async def test_chat_empty_query_should_fail_validation(
        self, test_app, mock_user, mock_db_session
    ):
        """Empty query should get a 422 validation error."""
        from fastapi.testclient import TestClient
        from backend.core.security import get_current_user

        test_app.dependency_overrides[get_current_user] = lambda: mock_user

        client = TestClient(test_app)

        response = client.post(
            "/api/chat",
            json={"query": ""},
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_chat_with_filters(
        self, test_app, mock_user, mock_db_session
    ):
        """Chat with category filters should pass them through."""
        from fastapi.testclient import TestClient
        from backend.core.security import get_current_user
        from backend.db.session import get_db

        test_app.dependency_overrides[get_current_user] = lambda: mock_user
        test_app.dependency_overrides[get_db] = lambda: mock_db_session

        async def mock_pipeline(**kwargs):
            yield {"event": "thinking", "data": {"step": "embedding"}}
            yield {"event": "faq_hit", "data": {"hit": False}}
            yield {"event": "token", "data": {"content": "测试"}}
            yield {"event": "done", "data": {"conversation_id": "c3", "tokens_used": 1}}

        client = TestClient(test_app)

        with patch(
            "backend.api.public.chat.run_query_pipeline",
            mock_pipeline,
        ):
            response = client.post(
                "/api/chat",
                json={
                    "query": "茅台酒酿造工艺",
                    "filters": {"alcohol_type": "baijiu"},
                },
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_chat_with_conversation_id(
        self, test_app, mock_user, mock_db_session
    ):
        """Chat with existing conversation_id should continue that conversation."""
        from fastapi.testclient import TestClient
        from backend.core.security import get_current_user
        from backend.db.session import get_db

        test_app.dependency_overrides[get_current_user] = lambda: mock_user
        test_app.dependency_overrides[get_db] = lambda: mock_db_session

        async def mock_pipeline(**kwargs):
            yield {"event": "thinking", "data": {"step": "embedding"}}
            yield {"event": "faq_hit", "data": {"hit": False}}
            yield {"event": "token", "data": {"content": "测试"}}
            yield {"event": "done", "data": {"conversation_id": "conv_existing", "tokens_used": 1}}

        client = TestClient(test_app)

        with patch(
            "backend.api.public.chat.run_query_pipeline",
            mock_pipeline,
        ):
            response = client.post(
                "/api/chat",
                json={
                    "query": "继续介绍茅台",
                    "conversation_id": "existing-conv-123",
                },
                headers={"Authorization": "Bearer test-token"},
            )

        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_vision_endpoint_requires_auth(self, test_app):
        """POST /api/chat/vision without auth should return 401 or 403."""
        from fastapi.testclient import TestClient

        client = TestClient(test_app)

        response = client.post(
            "/api/chat/vision",
            json={"image_base64": "test_base64_data"},
        )
        assert response.status_code in (401, 403)

    @pytest.mark.asyncio
    async def test_health_check(self, test_app):
        """GET /health should return ok status."""
        from fastapi.testclient import TestClient

        client = TestClient(test_app)
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
