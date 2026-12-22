"""OpenCV Zoo YuNet face detector (MIT License) with 5-point landmarks."""

from __future__ import annotations

import threading
from pathlib import Path

import cv2
import numpy as np

from packages.eventsnap_core.recognition.base import DetectedFace, FaceDetector


class YuNetFaceDetector(FaceDetector):
    """Thread-safe YuNet ONNX face detector outputting bboxes and 5 facial landmarks."""

    def __init__(
        self,
        model_path: Path | str,
        *,
        max_detect_dim: int = 1600,
        nms_threshold: float = 0.3,
        top_k: int = 5000,
    ) -> None:
        self.model_path = Path(model_path)
        if not self.model_path.is_file():
            raise FileNotFoundError(f"YuNet model not found at {self.model_path}")
        self.max_detect_dim = max_detect_dim
        self.nms_threshold = nms_threshold
        self.top_k = top_k
        self._tls = threading.local()

    @property
    def detector_id(self) -> str:
        return "yunet_2023mar"

    def _get_detector(self, min_confidence: float):
        det = getattr(self._tls, "detector", None)
        if det is None:
            det = cv2.FaceDetectorYN.create(
                model=str(self.model_path),
                config="",
                input_size=(320, 320),
                score_threshold=min_confidence,
                nms_threshold=self.nms_threshold,
                top_k=self.top_k,
            )
            self._tls.detector = det
            self._tls.score_threshold = min_confidence
        elif abs(getattr(self._tls, "score_threshold", -1.0) - min_confidence) > 1e-4:
            det.setScoreThreshold(min_confidence)
            self._tls.score_threshold = min_confidence
        return det

    def detect(
        self, image_bgr: np.ndarray, *, min_confidence: float = 0.75
    ) -> list[DetectedFace]:
        if image_bgr is None or image_bgr.size == 0:
            return []
        orig_h, orig_w = image_bgr.shape[:2]
        scale = 1.0
        detect_img = image_bgr
        max_dim = max(orig_h, orig_w)
        if max_dim > self.max_detect_dim:
            scale = self.max_detect_dim / float(max_dim)
            new_w = max(32, int(round(orig_w * scale)))
            new_h = max(32, int(round(orig_h * scale)))
            detect_img = cv2.resize(image_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)

        det_h, det_w = detect_img.shape[:2]
        detector = self._get_detector(min_confidence)
        detector.setInputSize((det_w, det_h))
        _, raw = detector.detect(detect_img)
        if raw is None or len(raw) == 0:
            return []

        inv_scale = 1.0 / scale
        faces: list[DetectedFace] = []
        for row in raw:
            # YuNet output: [x, y, w, h, x_re, y_re, x_le, y_le, x_nt, y_nt, x_rcm, y_rcm, x_lcm, y_lcm, score]
            x = int(round(float(row[0]) * inv_scale))
            y = int(round(float(row[1]) * inv_scale))
            w = int(round(float(row[2]) * inv_scale))
            h = int(round(float(row[3]) * inv_scale))
            landmarks = np.array(
                [
                    [row[4] * inv_scale, row[5] * inv_scale],
                    [row[6] * inv_scale, row[7] * inv_scale],
                    [row[8] * inv_scale, row[9] * inv_scale],
                    [row[10] * inv_scale, row[11] * inv_scale],
                    [row[12] * inv_scale, row[13] * inv_scale],
                ],
                dtype=np.float32,
            )
            score = float(row[14])
            faces.append(
                DetectedFace(
                    bbox=(x, y, w, h),
                    landmarks_5=landmarks,
                    confidence=score,
                    blur_score=0.0,
                )
            )
        return faces
