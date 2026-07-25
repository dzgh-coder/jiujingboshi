# ============================================================================
# 模块: vision/scene_classifier.py — 图像场景分类器
# ============================================================================
# 【功能】用 Qwen-VL-Max 判断上传图片属于 6 种酒类场景中的哪一种。
#         返回 scene_type 和对应该场景的详细分析 prompt。
#
# 【原理】两阶段图像分析 (Two-Stage Vision):
#   Stage 1 (本模块): 粗分类 — 判断这是什么类型的酒类图片
#   Stage 2 (pipeline.py): 精分析 — 按场景类型提取结构化信息
#   两阶段比一阶段更精确: 先确定"类目"，再按类目要求提取字段。
#   类比: 先问"这是酒标还是酒厂？"再问"上面写的什么品牌？"
#
# 【六种场景及对应的精分析要求】
#   label_recognition → 品牌名/酒种/产地/年份/酒精度/等级/批号
#   brewery_recognition → 酒厂名称/所在地/建筑/窖池/储酒容器
#   event_recognition → 活动类型/主办方/参展品牌/规模
#   tool_recognition → 工具名称/用途/适用酒种/传统vs现代
#   tasting_recognition → 酒体色泽/挂杯/气泡/杯型
#   heritage_recognition → 年代/出土地点/酒文化关联/现藏处
#
# 【引用】被 pipelines/vision/pipeline.py 的 Step 1 调用
# ============================================================================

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
    """图像场景分类器 — 用 Qwen-VL-Max 判断图片属于哪种酒类场景

    【选择 ChatOpenAI 的原因】
      langchain_community.ChatTongyi 未安装在 dev 环境
      → DashScope 兼容 OpenAI API 格式 → 用 langchain_openai.ChatOpenAI
      base_url 指向 DashScope 兼容端点即可正常工作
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
        self.llm = ChatOpenAI(
            model="qwen-vl-max",
            api_key=settings.qwen_api_key,
            base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
            temperature=0.0,    # 分类任务需要确定性
            max_tokens=512,
        )

    async def classify(self, image_base64: str) -> tuple[str, str]:
        """分类图片场景 → 返回 (scene_type, scene_prompt)

        【容错】模型返回非预期的场景名时，兜底为 "label_recognition"
        """
        message = HumanMessage(
            content=[
                {"type": "text", "text": CLASSIFICATION_PROMPT},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}},
            ]
        )
        response = await self.llm.ainvoke([message])
        scene_type = response.content.strip().lower()

        if scene_type not in self.SCENE_PROMPTS:
            scene_type = "label_recognition"  # 兜底)

        prompt = self.SCENE_PROMPTS[scene_type]
        return scene_type, prompt
