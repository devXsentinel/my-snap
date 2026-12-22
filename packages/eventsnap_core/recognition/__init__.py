"""Face recognition package."""

from packages.eventsnap_core.recognition.base import (
    DetectedFace,
    FaceDetector,
    FaceEmbedder,
    FaceRecognitionService,
    SearchMatch,
)
from packages.eventsnap_core.recognition.factory import (
    MODEL_SPECS,
    create_recognition_service,
    ensure_model_downloaded,
    get_recognition_service,
)

__all__ = [
    "DetectedFace",
    "FaceDetector",
    "FaceEmbedder",
    "FaceRecognitionService",
    "SearchMatch",
    "MODEL_SPECS",
    "create_recognition_service",
    "ensure_model_downloaded",
    "get_recognition_service",
]
