"""Model registry, downloader, and factory for commercially licensed face models."""

from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path
from typing import Literal

from packages.eventsnap_core.config import Settings, get_settings
from packages.eventsnap_core.recognition.aurafaces_embedder import AuraFaceEmbedder
from packages.eventsnap_core.recognition.base import FaceRecognitionService
from packages.eventsnap_core.recognition.sface_embedder import SFaceEmbedder
from packages.eventsnap_core.recognition.yunet_detector import YuNetFaceDetector

MODEL_SPECS: dict[str, dict[str, str]] = {
    "yunet": {
        "filename": "face_detection_yunet_2023mar.onnx",
        "license": "MIT",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
    },
    "sface": {
        "filename": "face_recognition_sface_2021dec.onnx",
        "license": "Apache-2.0",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
    },
    "aurafaces": {
        "filename": "glintr100.onnx",
        "license": "Apache-2.0",
        "hf_repo": "fal/AuraFace-v1",
        "hf_file": "glintr100.onnx",
        "url": "https://huggingface.co/fal/AuraFace-v1/resolve/main/glintr100.onnx",
    },
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_model_downloaded(model_key: Literal["yunet", "sface", "aurafaces"], models_dir: Path) -> Path:
    """Download a commercially permitted ONNX model if not already present locally."""
    import httpx

    spec = MODEL_SPECS[model_key]
    models_dir.mkdir(parents=True, exist_ok=True)
    target = models_dir / spec["filename"]
    if target.is_file() and target.stat().st_size > 10_000:
        return target

    tmp = target.with_suffix(".onnx.part")
    if "hf_repo" in spec:
        try:
            from huggingface_hub import hf_hub_download

            downloaded = hf_hub_download(
                repo_id=spec["hf_repo"],
                filename=spec["hf_file"],
                local_dir=str(models_dir),
            )
            dl_path = Path(downloaded)
            if dl_path.resolve() != target.resolve():
                target.write_bytes(dl_path.read_bytes())
            return target
        except Exception:
            pass

    with httpx.Client(follow_redirects=True, timeout=180.0) as client:
        with client.stream("GET", spec["url"]) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as fh:
                for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                    fh.write(chunk)
    tmp.replace(target)
    return target


def create_recognition_service(
    settings: Settings | None = None,
    *,
    auto_download: bool = True,
) -> FaceRecognitionService:
    """Instantiate the configured commercial-safe FaceRecognitionService."""
    cfg = settings or get_settings()
    yunet_path = cfg.models_dir / MODEL_SPECS["yunet"]["filename"]
    if not yunet_path.is_file() and auto_download:
        yunet_path = ensure_model_downloaded("yunet", cfg.models_dir)
    detector = YuNetFaceDetector(yunet_path)

    if cfg.recognition_backend == "yunet_sface":
        sface_path = cfg.models_dir / MODEL_SPECS["sface"]["filename"]
        if not sface_path.is_file() and auto_download:
            sface_path = ensure_model_downloaded("sface", cfg.models_dir)
        embedder = SFaceEmbedder(sface_path)
    else:
        aura_path = cfg.models_dir / MODEL_SPECS["aurafaces"]["filename"]
        if not aura_path.is_file() and auto_download:
            aura_path = ensure_model_downloaded("aurafaces", cfg.models_dir)
        embedder = AuraFaceEmbedder(aura_path, use_gpu=cfg.use_gpu)

    return FaceRecognitionService(
        detector=detector,
        embedder=embedder,
        min_face_size_px=cfg.min_face_size_px,
        selfie_min_face_size_px=cfg.selfie_min_face_size_px,
        min_blur_variance=cfg.min_blur_variance,
        detection_confidence=cfg.detection_confidence,
        selfie_detection_confidence=cfg.selfie_detection_confidence,
    )


@lru_cache(maxsize=1)
def get_recognition_service() -> FaceRecognitionService:
    return create_recognition_service()
