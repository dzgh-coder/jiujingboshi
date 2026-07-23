"""Unit tests for SceneClassifier -- scene type routing and prompt selection."""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock


# =========================================================================
# SceneClassifier
# =========================================================================

class TestSceneClassifier:
    """Tests for SceneClassifier class instantiation and attributes."""

    def test_module_importable(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        assert SceneClassifier is not None

    def test_six_scene_types_defined(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        expected = {
            "label_recognition",
            "brewery_recognition",
            "event_recognition",
            "tool_recognition",
            "tasting_recognition",
            "heritage_recognition",
        }
        assert set(SceneClassifier.SCENE_PROMPTS.keys()) == expected

    def test_classification_prompt_not_empty(self):
        from backend.pipelines.vision.scene_classifier import (
            CLASSIFICATION_PROMPT,
        )

        assert "label_recognition" in CLASSIFICATION_PROMPT
        assert "brewery_recognition" in CLASSIFICATION_PROMPT
        assert "event_recognition" in CLASSIFICATION_PROMPT
        assert "tool_recognition" in CLASSIFICATION_PROMPT
        assert "tasting_recognition" in CLASSIFICATION_PROMPT
        assert "heritage_recognition" in CLASSIFICATION_PROMPT

    def test_scene_prompts_not_empty(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        for scene_type, prompt in SceneClassifier.SCENE_PROMPTS.items():
            assert prompt, f"Prompt for {scene_type} should not be empty"


class TestSceneClassifierClassify:
    """Tests for SceneClassifier.classify() with mocked LLM via class-level patch."""

    # ------------------------------------------------------------------
    # Helper to mock ChatOpenAI.ainvoke
    # ------------------------------------------------------------------
    @staticmethod
    def _mock_ainvoke(return_text: str):
        """Return a patch context manager for ChatOpenAI.ainvoke.

        Uses class-level patching because ChatOpenAI is a Pydantic model
        whose instances reject attribute assignment.
        """
        mock_fn = AsyncMock()
        mock_resp = MagicMock()
        mock_resp.content = return_text
        mock_fn.return_value = mock_resp
        return patch(
            "backend.pipelines.vision.scene_classifier.ChatOpenAI.ainvoke",
            mock_fn,
        )

    @pytest.mark.asyncio
    async def test_classify_label_recognition(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("label_recognition") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            assert scene_type == "label_recognition"
            assert "品牌名" in prompt or "酒标" in prompt
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_brewery_recognition(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("brewery_recognition") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            assert scene_type == "brewery_recognition"
            assert "酒厂" in prompt
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_event_recognition(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("event_recognition") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            assert scene_type == "event_recognition"
            assert "活动" in prompt
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_tool_recognition(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("tool_recognition") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            assert scene_type == "tool_recognition"
            assert "设备" in prompt or "工具" in prompt
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_tasting_recognition(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("tasting_recognition") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            assert scene_type == "tasting_recognition"
            assert "酒体" in prompt or "品鉴" in prompt or "气泡" in prompt
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_heritage_recognition(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("heritage_recognition") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            assert scene_type == "heritage_recognition"
            assert "文物" in prompt or "出土" in prompt
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_unknown_scene_falls_back_to_label(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("something_unrecognized") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            # Should fall back to label_recognition
            assert scene_type == "label_recognition"
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_uppercase_response_normalized(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("Label_Recognition") as mock_ainvoke:
            scene_type, prompt = await classifier.classify("base64data")

            # Should be lowercased and matched
            assert scene_type == "label_recognition"
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_returns_tuple(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        classifier = SceneClassifier()
        with self._mock_ainvoke("label_recognition") as mock_ainvoke:
            result = await classifier.classify("base64data")

            assert isinstance(result, tuple)
            assert len(result) == 2
            assert isinstance(result[0], str)
            assert isinstance(result[1], str)
            mock_ainvoke.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_classify_message_structure(self):
        """Verify the message sent to the LLM has the correct structure."""
        from backend.pipelines.vision.scene_classifier import SceneClassifier
        from langchain_core.messages import HumanMessage

        classifier = SceneClassifier()
        with self._mock_ainvoke("label_recognition") as mock_ainvoke:
            await classifier.classify("dGVzdA==")

            call_args = mock_ainvoke.await_args
            messages = call_args[0][0]
            assert len(messages) == 1
            msg = messages[0]
            assert isinstance(msg, HumanMessage)
            content = msg.content
            assert isinstance(content, list)
            assert len(content) == 2
            # First part is text
            assert content[0]["type"] == "text"
            # Second part is image
            assert content[1]["type"] == "image_url"
            assert "dGVzdA==" in content[1]["image_url"]["url"]


class TestScenePromptsContent:
    """Validates the content of each scene prompt."""

    def test_label_recognition_prompt(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        prompt = SceneClassifier.SCENE_PROMPTS["label_recognition"]
        for keyword in ["品牌名", "酒种", "产地", "年份", "酒精度"]:
            assert keyword in prompt

    def test_brewery_recognition_prompt(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        prompt = SceneClassifier.SCENE_PROMPTS["brewery_recognition"]
        for keyword in ["酒厂名称", "所在地", "建筑风格"]:
            assert keyword in prompt

    def test_event_recognition_prompt(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        prompt = SceneClassifier.SCENE_PROMPTS["event_recognition"]
        for keyword in ["活动类型", "主办方"]:
            assert keyword in prompt

    def test_tool_recognition_prompt(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        prompt = SceneClassifier.SCENE_PROMPTS["tool_recognition"]
        for keyword in ["工具", "设备", "用途"]:
            assert keyword in prompt

    def test_tasting_recognition_prompt(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        prompt = SceneClassifier.SCENE_PROMPTS["tasting_recognition"]
        for keyword in ["酒体", "挂杯", "气泡"]:
            assert keyword in prompt

    def test_heritage_recognition_prompt(self):
        from backend.pipelines.vision.scene_classifier import SceneClassifier

        prompt = SceneClassifier.SCENE_PROMPTS["heritage_recognition"]
        for keyword in ["文物", "朝代", "出土"]:
            assert keyword in prompt
