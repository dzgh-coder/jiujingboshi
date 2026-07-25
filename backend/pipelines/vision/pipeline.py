# ============================================================================
# 模块: vision/pipeline.py — 多模态图像识别流水线编排器
# ============================================================================
# 【功能】将用户上传的酒类图片经过 4 个阶段识别并关联知识库。
#
# 【流水线】
#   图片(Base64) → [1.场景分类] → [2.Qwen-VL分析] → [3.知识关联ES] → [4.结果聚合]
#
# 【六种识别场景】
#   1. label_recognition: 酒标识别 (提取品牌/酒种/产地/年份/酒精度)
#   2. brewery_recognition: 酒厂/产区识别 (酒厂建筑/酿造车间/窖池)
#   3. event_recognition: 酒类活动 (品鉴会/酒展/拍卖/封坛大典)
#   4. tool_recognition: 酿造工具 (制曲/发酵/蒸馏/过滤设备)
#   5. tasting_recognition: 品鉴场景 (酒体色泽/挂杯/气泡)
#   6. heritage_recognition: 酒类文物 (古代酒器/出土文物)
#
# 【原理】Qwen-VL-Max 通过阿里云 DashScope 兼容接口调用:
#   - SceneClassifier 将 image_base64 + 分类prompt 发给模型
#   - 返回 scene_type → 选择对应的场景专用 prompt
#   - 再次调用模型按场景prompt提取结构化信息 (JSON)
#   - KnowledgeAssociator 在 ES 中搜索识别到的实体
#
# 【引用】被 api/public/chat.py 的 POST /api/chat/vision 调用
# ============================================================================

import json

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

from backend.core.config import get_settings
from backend.pipelines.vision.scene_classifier import SceneClassifier
from backend.pipelines.vision.knowledge_associator import KnowledgeAssociator

settings = get_settings()

ANALYSIS_SYSTEM_PROMPT = """你是一个酒类图像分析专家。请根据用户提供的场景类型和识别要求，从图片中提取结构化信息。

请以JSON格式返回结果，包含以下字段：
- scene_type: 场景类型
- entities: 识别到的实体列表，每个实体包含 name（名称）和 type（类型：品牌/酒种/产地/工具/活动/文物等）
- description: 对图片内容的文字描述（2-3句话）

只返回JSON，不要返回其他内容。"""


async def run_vision_pipeline(image_base64: str, user_id: str | None = None) -> dict:
    """执行完整视觉识别流水线

    【流程】
      1. SceneClassifier.classify(image) → (scene_type, scene_prompt)
      2. Qwen-VL-Max (image + analysis_prompt) → JSON {scene_type, entities, description}
      3. KnowledgeAssociator.associate(entities) → 每个 entity 附加 knowledge_links
      4. 展平所有 knowledge_links → 返回

    返回: {scene_type, entities, description, knowledge_links}
    """
    # Step 1: 场景分类 → 确定分析方向
    classifier = SceneClassifier()
    scene_type, scene_prompt = await classifier.classify(image_base64)

    # Step 2: 场景专用分析 → 调用 Qwen-VL-Max
    llm = ChatOpenAI(
        model="qwen-vl-max",
        api_key=settings.qwen_api_key,
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        temperature=0.0,
        max_tokens=1024,
    )

    analysis_prompt = (
        f"场景类型: {scene_type}\n\n"
        f"识别要求: {scene_prompt}\n\n"
        f"{ANALYSIS_SYSTEM_PROMPT}"
    )

    # 构建多模态消息 (文本 + 图片)
    message = HumanMessage(
        content=[
            {"type": "text", "text": analysis_prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_base64}"}},
        ]
    )
    response = await llm.ainvoke([message])

    # Step 3: 解析 JSON 响应 (容错处理)
    raw_text = response.content.strip() if response.content else ""
    try:
        result = json.loads(raw_text)
    except (json.JSONDecodeError, ValueError):
        result = {"scene_type": scene_type, "entities": [], "description": raw_text}

    result.setdefault("scene_type", scene_type)
    result.setdefault("entities", [])
    result.setdefault("description", "")

    # Step 4: 知识关联 — 每个实体在 ES 中搜索相关知识
    associator = KnowledgeAssociator()
    entities = await associator.associate(result["entities"])

    # Step 5: 展平 knowledge_links (方便前端一次性渲染)
    all_knowledge_links = [
        link for entity in entities for link in entity.get("knowledge_links", [])
    ]

    return {
        "scene_type": scene_type,
        "entities": entities,
        "description": result["description"],
        "knowledge_links": all_knowledge_links,
    }
