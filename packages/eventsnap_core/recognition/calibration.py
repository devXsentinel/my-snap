"""Threshold calibration workflow measuring FAR/FRR/F1 on labelled samples."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import cv2
import numpy as np

from packages.eventsnap_core.recognition.base import FaceRecognitionService


@dataclass(slots=True)
class ThresholdPoint:
    threshold: float
    far: float  # False Acceptance Rate (impostors falsely matched)
    frr: float  # False Rejection Rate (genuine pairs missed)
    precision: float
    recall: float
    f1: float


@dataclass(slots=True)
class CalibrationReport:
    model_version: str
    sample_count: int
    genuine_pairs: int
    impostor_pairs: int
    recommended_threshold: float
    eer: float
    eer_threshold: float
    curve: list[ThresholdPoint]


def evaluate_similarity_pairs(
    embeddings: np.ndarray,
    labels: list[str],
    *,
    model_version: str,
    thresholds: Iterable[float] | None = None,
) -> CalibrationReport:
    """Compute FAR, FRR, EER, and optimal F1 threshold from labelled L2-normalized embeddings."""
    if len(embeddings) < 2 or len(embeddings) != len(labels):
        raise ValueError("Need at least 2 matching embeddings and labels for calibration")

    sim_matrix = embeddings @ embeddings.T
    n = len(labels)
    genuine_scores: list[float] = []
    impostor_scores: list[float] = []

    for i in range(n):
        for j in range(i + 1, n):
            score = float(sim_matrix[i, j])
            if labels[i] == labels[j]:
                genuine_scores.append(score)
            else:
                impostor_scores.append(score)

    if not genuine_scores or not impostor_scores:
        raise ValueError("Calibration set must contain both same-person and different-person pairs")

    g_arr = np.asarray(genuine_scores, dtype=np.float32)
    i_arr = np.asarray(impostor_scores, dtype=np.float32)

    grid = list(thresholds) if thresholds is not None else [round(0.20 + 0.02 * k, 2) for k in range(31)]
    curve: list[ThresholdPoint] = []
    best_f1 = -1.0
    best_thr = 0.42
    min_eer_gap = 999.0
    eer = 1.0
    eer_thr = 0.42

    for thr in grid:
        tp = int(np.sum(g_arr >= thr))
        fn = int(np.sum(g_arr < thr))
        fp = int(np.sum(i_arr >= thr))
        tn = int(np.sum(i_arr < thr))

        far = fp / max(1, fp + tn)
        frr = fn / max(1, tp + fn)
        precision = tp / max(1, tp + fp)
        recall = tp / max(1, tp + fn)
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        curve.append(
            ThresholdPoint(
                threshold=float(thr),
                far=round(far, 5),
                frr=round(frr, 5),
                precision=round(precision, 5),
                recall=round(recall, 5),
                f1=round(f1, 5),
            )
        )
        if f1 > best_f1:
            best_f1 = f1
            best_thr = float(thr)
        gap = abs(far - frr)
        if gap < min_eer_gap:
            min_eer_gap = gap
            eer = (far + frr) / 2.0
            eer_thr = float(thr)

    return CalibrationReport(
        model_version=model_version,
        sample_count=n,
        genuine_pairs=len(genuine_scores),
        impostor_pairs=len(impostor_scores),
        recommended_threshold=best_thr,
        eer=round(eer, 5),
        eer_threshold=eer_thr,
        curve=curve,
    )


def calibrate_from_directory(
    samples_root: Path,
    engine: FaceRecognitionService,
) -> CalibrationReport:
    """Expect structure `samples_root/<person_id>/*.jpg` and evaluate thresholds."""
    embeddings: list[np.ndarray] = []
    labels: list[str] = []

    for person_dir in sorted(p for p in samples_root.iterdir() if p.is_dir()):
        for img_path in sorted(person_dir.iterdir()):
            if img_path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
                continue
            img = cv2.imread(str(img_path))
            if img is None:
                continue
            faces = engine.detect_faces(img, is_selfie=True, only_usable=True)
            if len(faces) != 1 or faces[0].aligned_crop is None:
                continue
            emb = engine.generate_embedding(faces[0].aligned_crop)
            embeddings.append(emb)
            labels.append(person_dir.name)

    if not embeddings:
        raise ValueError(f"No single-face sample images found under {samples_root}")

    return evaluate_similarity_pairs(
        np.vstack(embeddings),
        labels,
        model_version=engine.model_version,
    )
