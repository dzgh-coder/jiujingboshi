"""Unit tests for Generator (structural, no real LLM calls)."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestGenerator:
    """Structural tests for the Generator class — system prompt and message construction."""

    @patch("backend.pipelines.query.generator.ChatDeepSeek")
    def test_instantiation(self, MockChatDeepSeek):
        from backend.pipelines.query.generator import Generator

        gen = Generator()
        MockChatDeepSeek.assert_called_once()
        call_kwargs = MockChatDeepSeek.call_args.kwargs
        assert call_kwargs["streaming"] is True

    @patch("backend.pipelines.query.generator.ChatDeepSeek")
    @pytest.mark.asyncio
    async def test_generate_stream_basic(self, MockChatDeepSeek):
        from backend.pipelines.query.generator import Generator

        mock_llm = MockChatDeepSeek.return_value
        # Simulate streaming chunks
        tokens = ["茅台", "酒", "产于", "贵州"]

        async def mock_astream(messages):
            for t in tokens:
                chunk = MagicMock()
                chunk.content = t
                yield chunk

        mock_llm.astream = mock_astream

        gen = Generator()
        result = []
        async for token in gen.generate_stream("参考文档内容", "茅台产地在哪里？"):
            result.append(token)

        assert result == tokens
        assert "".join(result) == "茅台酒产于贵州"

    @patch("backend.pipelines.query.generator.ChatDeepSeek")
    @pytest.mark.asyncio
    async def test_generate_stream_with_history(self, MockChatDeepSeek):
        from backend.pipelines.query.generator import Generator

        mock_llm = MockChatDeepSeek.return_value

        async def mock_astream(messages):
            yield MagicMock(content="回答")

        mock_llm.astream = mock_astream

        gen = Generator()
        history = [
            {"role": "user", "content": "茅台是哪年创立的？"},
            {"role": "assistant", "content": "茅台创立于1951年。"},
        ]
        result = []
        async for token in gen.generate_stream("context", "那它的工艺呢？", history=history):
            result.append(token)
        assert result == ["回答"]

    @patch("backend.pipelines.query.generator.ChatDeepSeek")
    @pytest.mark.asyncio
    async def test_generate_stream_without_history(self, MockChatDeepSeek):
        """No history should work fine — history defaults to empty list."""
        from backend.pipelines.query.generator import Generator

        mock_llm = MockChatDeepSeek.return_value

        async def mock_astream(messages):
            yield MagicMock(content="token1")

        mock_llm.astream = mock_astream

        gen = Generator()
        result = []
        async for token in gen.generate_stream("ctx", "q"):
            result.append(token)
        assert result == ["token1"]


class TestSystemPrompt:
    """Verify the system prompt is as defined in the spec."""

    def test_system_prompt_content(self):
        from backend.pipelines.query.generator import SYSTEM_PROMPT
        assert "酒经博士" in SYSTEM_PROMPT
        assert "精通全球酒类知识的专家" in SYSTEM_PROMPT
        assert "参考文档" in SYSTEM_PROMPT
        assert "参考来源" in SYSTEM_PROMPT
