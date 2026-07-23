"""Vision pipeline orchestrator — coordinates classification, analysis, and association."""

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


async def run_vision_pipeline(
    image_base64: str, user_id: str | None = None
) -> dict:
    """Run the full vision pipeline: classify -> analyze -> associate.

    Flow:
        1. SceneClassifier.classify() determines the scene type and
           returns the corresponding scene-specific prompt.
        2. The image is sent to Qwen-VL-Max again with the scene-specific
           prompt for structured analysis (JSON output with entities and
           description).
        3. KnowledgeAssociator.associate() searches the ES knowledge base
           for each recognized entity, enriching results with knowledge
           links.

    Args:
        image_base64: Base64-encoded image data (JPEG preferred).
        user_id: Optional user ID for logging / audit trail.

    Returns:
        A dict with the following keys:
            scene_type (str): One of the 6 scene types.
            entities (list[dict]): Recognized entities, each enriched with
                knowledge_links from the ES knowledge base.
            description (str): Natural-language description of the image.
            knowledge_links (list[dict]): Flattened list of all knowledge
                links found across entities (deduplication is the caller's
                responsibility if needed).
    """
    # Step 1: Scene Classification
    classifier = SceneClassifier()
    scene_type, scene_prompt = await classifier.classify(image_base64)

    # Step 2: Scene-specific analysis via Qwen-VL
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

    message = HumanMessage(
        content=[
            {"type": "text", "text": analysis_prompt},
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/jpeg;base64,{image_base64}"
                },
            },
        ]
    )
    response = await llm.ainvoke([message])

    # Step 3: Parse structured JSON from model response
    raw_text = response.content.strip() if response.content else ""
    try:
        result = json.loads(raw_text)
    except (json.JSONDecodeError, ValueError):
        result = {
            "scene_type": scene_type,
            "entities": [],
            "description": raw_text,
        }

    result.setdefault("scene_type", scene_type)
    result.setdefault("entities", [])
    result.setdefault("description", "")

    # Step 4: Associate entities with knowledge base via ES
    associator = KnowledgeAssociator()
    entities = await associator.associate(result["entities"])

    # Step 5: Flatten knowledge links for top-level convenience
    all_knowledge_links = [
        link for entity in entities for link in entity.get("knowledge_links", [])
    ]

    return {
        "scene_type": scene_type,
        "entities": entities,
        "description": result["description"],
        "knowledge_links": all_knowledge_links,
    }
