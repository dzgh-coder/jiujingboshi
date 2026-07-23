"""Scene Classifier: classify image into 1 of 6 scene types and return appropriate prompt."""

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

from backend.core.config import get_settings

settings = get_settings()

CLASSIFICATION_PROMPT = """你是一个酒类图像场景分类专家。请分析这张图片，判断它属于以下哪种场景：

1. label_recognition - 酒标识别（酒瓶标签、酒标特写）
2. brewery_recognition - 酒厂/产区识别（酒厂建筑、酿造车间、窖池、产区风景）
3. event_recognition - 酒类活动识别（品鉴会、酒展、拍卖、封坛大典、开酿节）
4. tool_recognition - 酿造工具识别（制曲、发酵、蒸馏、过滤、灌装设备）
5. tasting_recognition - 品鉴场景（酒杯中的酒液、挂杯、气泡）
6. heritage_recognition - 酒类文物识别（古代酒器、出土文物、历史遗迹）

请只返回场景类型名称（如 "label_recognition"），不要返回其他内容。"""


class SceneClassifier:
    """Classify image into 1 of 6 scene types, return appropriate prompt.

    Uses Qwen-VL-Max (via DashScope OpenAI-compatible API) for classification.
    The classify() method sends the image to the model with a classification prompt,
    then maps the result to the corresponding scene-specific prompt.

    六种场景类型:
    - label_recognition: 酒标识别
    - brewery_recognition: 酒厂/产区识别
    - event_recognition: 酒类活动识别
    - tool_recognition: 酿造工具识别
    - tasting_recognition: 品鉴场景
    - heritage_recognition: 酒类文物识别
    """

    SCENE_PROMPTS = {
        "label_recognition": (
            "提取: 品牌名、酒种类型、产地、年份、酒精度、等级、生产批号"
        ),
        "brewery_recognition": (
            "识别: 酒厂名称、所在地、建筑风格、窖池规模、"
            "储酒容器类型(橡木桶/陶坛/不锈钢罐)、可推断的产能和历史信息"
        ),
        "event_recognition": (
            "识别: 活动类型(品鉴会/酒展/拍卖/封坛大典/开酿节)、主办方、"
            "参展品牌、活动规模、是否有行业影响力的评选或发布"
        ),
        "tool_recognition": (
            "识别: 工具/设备名称、用途(制曲/发酵/蒸馏/过滤/灌装)、"
            "适用酒种、传统工艺vs现代设备、工作原理简述"
        ),
        "tasting_recognition": (
            "分析: 酒体色泽(年份推断)、挂杯情况(酒精度/糖度推断)、"
            "气泡形态(起泡酒品质)、杯型选用是否得当"
        ),
        "heritage_recognition": (
            "识别: 文物年代/朝代、出土地点、与何种酒类文化相关、"
            "历史意义、现藏何处"
        ),
    }

    def __init__(self) -> None:
        # Uses ChatOpenAI with DashScope compatible endpoint because:
        # (1) langchain_community.ChatTongyi is not installed in the dev env;
        # (2) DashScope offers an OpenAI-compatible API at /compatible-mode/v1
        # (3) langchain_openai is already a project dependency.
        self.llm = ChatOpenAI(
            model="qwen-vl-max",
            api_key=settings.qwen_api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            temperature=0.0,
            max_tokens=512,
        )

    async def classify(self, image_base64: str) -> tuple[str, str]:
        """Classify image scene type and return (scene_type, prompt).

        Args:
            image_base64: Base64-encoded image data (JPEG preferred).

        Returns:
            Tuple of (scene_type, scene_specific_prompt).
            scene_type is one of the keys in SCENE_PROMPTS.
            Falls back to "label_recognition" if the model returns an
            unrecognized scene type.
        """
        message = HumanMessage(
            content=[
                {"type": "text", "text": CLASSIFICATION_PROMPT},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/jpeg;base64,{image_base64}"
                    },
                },
            ]
        )
        response = await self.llm.ainvoke([message])
        scene_type = response.content.strip().lower()

        # Validate scene type; default to label_recognition
        if scene_type not in self.SCENE_PROMPTS:
            scene_type = "label_recognition"

        prompt = self.SCENE_PROMPTS[scene_type]
        return scene_type, prompt
