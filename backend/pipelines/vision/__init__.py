# ============================================================================
# 视觉识别流水线 (vision)
# ============================================================================
# 【功能】多模态图像识别 — 上传酒类相关图片，AI 识别场景并关联知识库。
#         支持 6 种场景 (酒标/酒厂/活动/工具/品鉴/文物)。
#
# 【三个组件】
#   - scene_classifier.py: 用 Qwen-VL-Max 判断图片场景类型
#   - knowledge_associator.py: 识别到的实体在 ES 中搜索相关知识
#   - pipeline.py: 编排上述步骤，协调场景分类 → 精分析 → 知识关联
#
# 【引用】被 api/public/chat.py 的 POST /api/chat/vision 端点调用
# ============================================================================
"""Vision Pipeline: multimodal image recognition for alcohol-related content."""

from backend.pipelines.vision.scene_classifier import SceneClassifier
from backend.pipelines.vision.knowledge_associator import KnowledgeAssociator
from backend.pipelines.vision.pipeline import run_vision_pipeline

__all__ = ["SceneClassifier", "KnowledgeAssociator", "run_vision_pipeline"]
