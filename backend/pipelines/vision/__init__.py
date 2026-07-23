"""Vision Pipeline: multimodal image recognition for alcohol-related content."""

from backend.pipelines.vision.scene_classifier import SceneClassifier
from backend.pipelines.vision.knowledge_associator import KnowledgeAssociator
from backend.pipelines.vision.pipeline import run_vision_pipeline

__all__ = ["SceneClassifier", "KnowledgeAssociator", "run_vision_pipeline"]
