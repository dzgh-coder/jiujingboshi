"""Unit tests for PostProcessor: citations, health reminder, FAQ cache."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestExtractCitations:
    """Tests for citation extraction from generated responses."""

    def test_extract_citations_no_sources_section(self):
        from backend.pipelines.query.post_processor import PostProcessor

        response = "这是关于茅台酒的介绍。茅台产于贵州仁怀。"
        body, sources = PostProcessor.extract_citations(response)
        assert body == response
        assert sources == []

    def test_extract_citations_with_sources(self):
        from backend.pipelines.query.post_processor import PostProcessor

        response = (
            "茅台酒是酱香型白酒的代表。[1]\n\n"
            "郎酒也是酱香型白酒。[2]\n"
            "\n"
            "🔖 参考来源:\n"
            "- [1] 《中国白酒品鉴指南》第1章 §1.1 贵州茅台\n"
            "- [2] 《中国白酒品鉴指南》第1章 §1.2 四川郎酒"
        )
        body, sources = PostProcessor.extract_citations(response)
        assert "茅台酒是酱香型白酒的代表" in body
        assert "参考来源" not in body
        assert len(sources) == 2
        assert sources[0]["index"] == 1
        assert sources[0]["label"] == "《中国白酒品鉴指南》第1章 §1.1 贵州茅台"
        assert sources[1]["index"] == 2
        assert sources[1]["label"] == "《中国白酒品鉴指南》第1章 §1.2 四川郎酒"

    def test_extract_citations_alternative_marker(self):
        from backend.pipelines.query.post_processor import PostProcessor

        response = (
            "介绍内容。\n"
            "参考来源:\n"
            "- [1] 文档A\n"
        )
        _, sources = PostProcessor.extract_citations(response)
        assert len(sources) == 1
        assert sources[0]["index"] == 1

    def test_extract_citations_empty_response(self):
        from backend.pipelines.query.post_processor import PostProcessor
        body, sources = PostProcessor.extract_citations("")
        assert body == ""
        assert sources == []


class TestHealthReminder:
    """Tests for health reminder keyword and ABV tracking."""

    def test_check_health_reminder_binge_keyword(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = MagicMock()
        pp = PostProcessor(mock_redis)

        result = pp.check_health_reminder("怎么喝醉最快？", "user_001")
        assert result is not None
        assert "温馨提示" in result

    def test_check_health_reminder_normal_query(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = MagicMock()
        pp = PostProcessor(mock_redis)

        result = pp.check_health_reminder("茅台哪年创立的？", "user_001")
        assert result is None

    def test_check_health_reminder_no_user_id(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = MagicMock()
        pp = PostProcessor(mock_redis)

        result = pp.check_health_reminder("喝醉酒怎么办", "")
        assert result is None

    def test_check_health_reminder_high_abv_consecutive(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = MagicMock()
        pp = PostProcessor(mock_redis)

        # Reset tracker for this user first
        pp._high_abv_tracker.pop("user_002", None)

        # 1st query: high ABV — no reminder
        assert pp.check_health_reminder("53度白酒推荐", "user_002") is None
        # 2nd query: high ABV — no reminder
        assert pp.check_health_reminder("52度白酒有什么特点", "user_002") is None
        # 3rd query: should trigger
        result = pp.check_health_reminder("威士忌推荐", "user_002")
        assert result is not None
        assert "温馨提示" in result
        # Counter should be reset after triggering
        assert pp._high_abv_tracker.get("user_002", 0) == 0

    def test_check_health_reminder_resets_on_normal(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = MagicMock()
        pp = PostProcessor(mock_redis)

        pp._high_abv_tracker.pop("user_003", None)

        # First query: high ABV
        pp.check_health_reminder("白酒推荐", "user_003")
        assert pp._high_abv_tracker["user_003"] == 1
        # Second query: normal — should reset
        pp.check_health_reminder("你好", "user_003")
        assert pp._high_abv_tracker["user_003"] == 0

    def test_explicit_abv_value_detection(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = MagicMock()
        pp = PostProcessor(mock_redis)
        pp._high_abv_tracker.pop("user_004", None)

        # 60度 is above the 40% threshold
        pp.check_health_reminder("60度白酒怎么喝", "user_004")
        assert pp._high_abv_tracker["user_004"] == 1


class TestCacheToFaq:
    """Tests for FAQ cache writing."""

    @pytest.mark.asyncio
    async def test_cache_to_faq_calls_store(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = AsyncMock()
        pp = PostProcessor(mock_redis)
        pp.faq.store = AsyncMock()

        await pp.cache_to_faq(
            query_vector=[0.1, 0.2, 0.3],
            answer="测试答案",
            sources=[{"index": 1, "label": "来源1"}],
        )

        pp.faq.store.assert_awaited_once()
        args = pp.faq.store.await_args.args
        assert args[0] == [0.1, 0.2, 0.3]  # query_vector
        assert args[1] == "测试答案"  # answer
        assert args[2] == [{"index": 1, "label": "来源1"}]  # sources

    @pytest.mark.asyncio
    async def test_cache_to_faq_silent_on_error(self):
        from backend.pipelines.query.post_processor import PostProcessor

        mock_redis = AsyncMock()
        pp = PostProcessor(mock_redis)
        pp.faq.store = AsyncMock(side_effect=Exception("Redis down"))

        # Should not raise
        await pp.cache_to_faq([0.1], "answer", [])
