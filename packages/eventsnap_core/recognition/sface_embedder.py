"""OpenCV Zoo SFace embedder (Apache-2.0, 128-d lightweight fallback/CPU engine)."""

from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

from packages.eventsnap_core.recognition.alignment import l2_normalize
from packages.eventsnap_core.recognition.base import FaceEmbedder


class SFaceEmbedder(FaceEmbedder):
    """OpenCV FaceRecognizerSF ONNX embedder (Apache-2.0, 128-d)."""

    def __init__(self, model_path: Path | str) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"SFace model not found at {self.model_path}")
        self._tls = threading.local()

    @property
    def embedder_id(self) -> str:
        return "sface_2021dec_128d"

    @property
    def embedding_dim(self) -> int:
        return 128

    @property
    def execution_provider(self) -> str:
        return "OpenCVDNNCPU"

    def _get_recognizer(self):
        rec = getattr(self._tls, "recognizer", None)
        if rec is None:
            rec = cv2.FaceRecognizerSF.create(str(self.model_path), "")
            self._tls.recognizer = rec
        return rec

    def embed_batch(self, aligned_faces_bgr: list[np.ndarray]) -> np.ndarray:
        if not aligned_faces_bgr:
            return np.empty((0, self.embedding_dim), dtype=np.float32)
        rec = self._get_recognizer()
        rows: list[np.ndarray] = []
        for crop in aligned_faces_bgr:
            if crop.shape[:2] != (112, 112):
                crop = cv2.resize(crop, (112, 112), interpolation=cv2.INTER_LINEAR)
            feat = rec.feature(np.ascontiguousarray(crop))
            rows.append(np.array(feat, dtype=np.float32, copy=True).reshape(-1))
        return l2_normalize(np.vstack(rows).astype(np.float32))
