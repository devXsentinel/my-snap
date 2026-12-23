"""Face alignment, normalization, and quality gating shared by indexer and search worker."""

from __future__ import annotations

from typing import Optional

import cv2
import numpy as np

# Canonical 5-point ArcFace 112x112 alignment template (right_eye, left_eye, nose, right_mouth, left_mouth)
ARCFACE_DST_112 = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


def align_face_5pt(
    image_bgr: np.ndarray,
    landmarks_5: np.ndarray,
    output_size: tuple[int, int] = (112, 112),
) -> np.ndarray:
    """Warp a face region to canonical 112x112 ArcFace coordinates using 5 landmarks."""
    src = np.asarray(landmarks_5, dtype=np.float32).reshape(5, 2)
    dst = ARCFACE_DST_112.copy()
    if output_size != (112, 112):
        dst[:, 0] *= output_size[0] / 112.0
        dst[:, 1] *= output_size[1] / 112.0

    matrix, _ = cv2.estimateAffinePartial2D(src, dst, method=cv2.LMEDS)
    if matrix is None:
        # Fallback to tight bbox crop resize if landmark estimation degenerates
        x_min = max(0, int(np.min(src[:, 0])) - 10)
        y_min = max(0, int(np.min(src[:, 1])) - 10)
        x_max = min(image_bgr.shape[1], int(np.max(src[:, 0])) + 10)
        y_max = min(image_bgr.shape[0], int(np.max(src[:, 1])) + 10)
        crop = image_bgr[y_min:y_max, x_min:x_max]
        if crop.size == 0:
            return np.zeros((output_size[1], output_size[0], 3), dtype=np.uint8)
        return cv2.resize(crop, output_size, interpolation=cv2.INTER_LINEAR)

    return cv2.warpAffine(
        image_bgr,
        matrix,
        output_size,
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(0, 0, 0),
    )


def compute_blur_variance(face_bgr: np.ndarray) -> float:
    """Compute Laplacian variance sharpness metric (higher = sharper)."""
    if face_bgr.size == 0:
        return 0.0
    resized = cv2.resize(face_bgr, (96, 96), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def validate_face_geometry(
    *,
    bbox: tuple[int, int, int, int],
    landmarks_5: np.ndarray,
    image_shape: tuple[int, int],
    min_size_px: int,
    blur_score: float,
    min_blur_variance: float,
) -> tuple[bool, Optional[str]]:
    """Reject tiny, severely occluded, out-of-frame, or blurry faces."""
    x, y, w, h = bbox
    img_h, img_w = image_shape

    if w < min_size_px or h < min_size_px:
        return False, f"face_too_small ({w}x{h} < {min_size_px}px)"

    if blur_score < min_blur_variance:
        return False, f"face_too_blurry (sharpness {blur_score:.1f} < {min_blur_variance:.1f})"

    # Inter-ocular distance sanity check
    eye_dist = float(np.linalg.norm(landmarks_5[0] - landmarks_5[1]))
    if eye_dist < max(10.0, min_size_px * 0.2):
        return False, "face_extreme_angle_or_occluded"

    # Check majority of face box lies inside image bounds
    ix0, iy0 = max(0, x), max(0, y)
    ix1, iy1 = min(img_w, x + w), min(img_h, y + h)
    visible_area = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    if visible_area < 0.65 * (w * h):
        return False, "face_clipped_at_edge"

    return True, None


def l2_normalize(vectors: np.ndarray) -> np.ndarray:
    """L2-normalize 1D or 2D float32 embedding vectors safely."""
    arr = np.asarray(vectors, dtype=np.float32)
    if arr.ndim == 1:
        norm = float(np.linalg.norm(arr))
        return arr / max(norm, 1e-12)
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms = np.maximum(norms, 1e-12)
    return arr / norms
