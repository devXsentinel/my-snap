"""fal/AuraFace-v1 ResNet100 ONNX face embedder (Apache-2.0 commercial-safe)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from packages.eventsnap_core.recognition.alignment import l2_normalize
from packages.eventsnap_core.recognition.base import FaceEmbedder


class AuraFaceEmbedder(FaceEmbedder):
    """ONNX Runtime embedder for fal/AuraFace-v1 (glintr100.onnx, 512-d, Apache-2.0)."""

    def __init__(self, model_path: Path | str, *, use_gpu: bool = True) -> None:
        import onnxruntime as ort

        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"AuraFace model not found at {self.model_path}")

        ort.set_default_logger_severity(3)
        available = ort.get_available_providers()
        providers = (
            ["CUDAExecutionProvider", "CPUExecutionProvider"]
            if use_gpu and "CUDAExecutionProvider" in available
            else ["CPUExecutionProvider"]
        )
        sess_opts = ort.SessionOptions()
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self._session = ort.InferenceSession(
            str(self.model_path), sess_options=sess_opts, providers=providers
        )
        self._input_name = self._session.get_inputs()[0].name
        self._provider = self._session.get_providers()[0]

    @property
    def embedder_id(self) -> str:
        return "aurafaces_v1_r100_512d"

    @property
    def embedding_dim(self) -> int:
        return 512

    @property
    def execution_provider(self) -> str:
        return self._provider

    @staticmethod
    def _preprocess_batch(aligned_faces_bgr: list[np.ndarray]) -> np.ndarray:
        batch = np.empty((len(aligned_faces_bgr), 3, 112, 112), dtype=np.float32)
        for idx, face_bgr in enumerate(aligned_faces_bgr):
            if face_bgr.shape[:2] != (112, 112):
                face_bgr = cv2.resize(face_bgr, (112, 112), interpolation=cv2.INTER_LINEAR)
            rgb = cv2.cvtColor(face_bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
            norm = (rgb - 127.5) / 127.5
            batch[idx] = np.transpose(norm, (2, 0, 1))
        return batch

    def embed_batch(self, aligned_faces_bgr: list[np.ndarray]) -> np.ndarray:
        if not aligned_faces_bgr:
            return np.empty((0, self.embedding_dim), dtype=np.float32)
        tensor = self._preprocess_batch(aligned_faces_bgr)
        outputs = self._session.run(None, {self._input_name: tensor})[0]
        return l2_normalize(np.asarray(outputs, dtype=np.float32))
