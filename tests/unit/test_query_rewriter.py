"""Structural tests for QueryRewriter.

Actual LLM calls require a real API key, so these tests verify:
1. Class instantiation
2. The no-history fast path (returns original query unchanged)
3. Prompt and message structure (via mock)
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestQueryRewriter:
    """Structural tests for the QueryRewriter class."""

    @patch("backend.pipelines.query.query_rewriter.ChatDeepSeek")
    def test_instantiation(self, MockChatDeepSeek):
        """Verify QueryRewriter can be instantiated and configures the LLM."""
        from backend.pipelines.query.query_rewriter import QueryRewriter
        from backend.core.config import get_settings

        settings = get_settings()
        rewriter = QueryRewriter()

        MockChatDeepSeek.assert_called_once_with(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            temperature=0.0,
        )

    @patch("backend.pipelines.query.query_rewriter.ChatDeepSeek")
    @pytest.mark.asyncio
    async def test_rewrite_no_history(self, MockChatDeepSeek):
        """No history should return the original query unchanged (fast path)."""
        from backend.pipelines.query.query_rewriter import QueryRewriter

        rewriter = QueryRewriter()
        result = await rewriter.rewrite("茅台哪年创立的", [])
        assert result == "茅台哪年创立的"

    @patch("backend.pipelines.query.query_rewriter.ChatDeepSeek")
    @pytest.mark.asyncio
    async def test_rewrite_no_history_empty_list(self, MockChatDeepSeek):
        """An empty history list should also return the original query unchanged."""
        from backend.pipelines.query.query_rewriter import QueryRewriter

        rewriter = QueryRewriter()
        result = await rewriter.rewrite("五粮液产地", [])
        assert result == "五粮液产地"

    @patch("backend.pipelines.query.query_rewriter.ChatDeepSeek")
    @pytest.mark.asyncio
    async def test_rewrite_with_history_calls_llm(self, MockChatDeepSeek):
        """With history, the LLM should be called with the correct messages."""
        mock_instance = MockChatDeepSeek.return_value
        mock_response = MagicMock()
        mock_response.content = "茅台的酿造工艺是什么？"
        mock_instance.ainvoke = AsyncMock(return_value=mock_response)

        from backend.pipelines.query.query_rewriter import QueryRewriter

        rewriter = QueryRewriter()
        history = [
            {"role": "user", "content": "茅台是哪年创立的？"},
            {"role": "assistant", "content": "贵州茅台酒成立于1951年。"},
        ]
        result = await rewriter.rewrite("那它的酿造工艺呢？", history)

        # Verify the LLM was called
        mock_instance.ainvoke.assert_awaited_once()
        # Verify the rewritten result
        assert result == "茅台的酿造工艺是什么？"

    @patch("backend.pipelines.query.query_rewriter.ChatDeepSeek")
    @pytest.mark.asyncio
    async def test_rewrite_history_truncated_to_10(self, MockChatDeepSeek):
        """Only the last 10 history entries should be included."""
        mock_instance = MockChatDeepSeek.return_value
        mock_response = MagicMock()
        mock_response.content = "独立查询"
        mock_instance.ainvoke = AsyncMock(return_value=mock_response)

        from backend.pipelines.query.query_rewriter import QueryRewriter

        rewriter = QueryRewriter()

        # Build 15-turn history
        history = [
            {"role": "user" if i % 2 == 0 else "assistant", "content": f"msg{i}"}
            for i in range(15)
        ]

        await rewriter.rewrite("当前问题", history)

        # Check that the prompt contains only messages 5-14 (last 10)
        call_args = mock_instance.ainvoke.await_args
        messages = call_args.args[0]  # first positional arg = messages list
        # messages[0] is SystemMessage, messages[1] is HumanMessage with history text
        human_content = messages[1].content
        # msg5 through msg14 should be included, msg0 through msg4 should not
        assert "msg5" in human_content
        assert "msg14" in human_content
        assert "msg0" not in human_content
        assert "msg4" not in human_content

    def test_rewrite_system_prompt_imported(self):
        """Verify the system prompt constant is importable and non-empty."""
        from backend.pipelines.query.query_rewriter import REWRITE_SYSTEM_PROMPT

        assert REWRITE_SYSTEM_PROMPT
        assert "查询改写助手" in REWRITE_SYSTEM_PROMPT
