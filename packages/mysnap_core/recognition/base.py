"""Modular face recognition abstraction and orchestration pipeline."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

import numpy as np

if TYPE_CHECKING:
    from packages.mysnap_core.db.sqlite_repo import SQLiteMetadataStore
    from packages.mysnap_core.index.faiss_store import FaissVectorStore


@dataclass(slots=True)
class DetectedFace:
    """Represents a detected face and its quality/alignment metadata."""

    bbox: tuple[int, int, int, int]  # (x, y, w, h)
    landmarks_5: np.ndarray  # shape (5, 2) float32
    confidence: float
    blur_score: float
    aligned_crop: Optional[np.ndarray] = None  # BGR (112, 112, 3)
    is_usable: bool = True
    rejection_reason: Optional[str] = None


@dataclass(slots=True)
class SearchMatch:
    """Deduplicated photo-level similarity match."""

    photo_id: str
    similarity_score: float
    embedding_reference: int


class FaceDetector(ABC):
    """Abstract face detector returning bounding boxes + 5 facial landmarks."""

    @property
    @abstractmethod
    def detector_id(self) -> str: ...

    @abstractmethod
    def detect(self, image_bgr: np.ndarray, *, min_confidence: float = 0.75) -> list[DetectedFace]: ...


class FaceEmbedder(ABC):
    """Abstract face embedding extractor returning L2-normalized vectors."""

    @property
    @abstractmethod
    def embedder_id(self) -> str: ...

    @property
    @abstractmethod
    def embedding_dim(self) -> int: ...

    @property
    @abstractmethod
    def execution_provider(self) -> str: ...

    @abstractmethod
    def embed_batch(self, aligned_faces_bgr: list[np.ndarray]) -> np.ndarray:
        """Compute L2-normalized float32 embeddings of shape (N, embedding_dim)."""
        ...


class FaceRecognitionService:
    """High-level modular face recognition engine combining detector, aligner, embedder, and FAISS."""

    def __init__(
        self,
        *,
        detector: FaceDetector,
        embedder: FaceEmbedder,
        min_face_size_px: int = 40,
        selfie_min_face_size_px: int = 80,
        min_blur_variance: float = 35.0,
        detection_confidence: float = 0.75,
        selfie_detection_confidence: float = 0.80,
    ) -> None:
        self.detector = detector
        self.embedder = embedder
        self.min_face_size_px = min_face_size_px
        self.selfie_min_face_size_px = selfie_min_face_size_px
        self.min_blur_variance = min_blur_variance
        self.detection_confidence = detection_confidence
        self.selfie_detection_confidence = selfie_detection_confidence

    @property
    def model_version(self) -> str:
        return f"{self.detector.detector_id}+{self.embedder.embedder_id}"

    @property
    def embedding_dim(self) -> int:
        return self.embedder.embedding_dim

    def detect_faces(
        self,
        image_bgr: np.ndarray,
        *,
        is_selfie: bool = False,
        only_usable: bool = False,
    ) -> list[DetectedFace]:
        """Detect faces, align 112x112 crops, and apply quality/blur gating."""
        from packages.mysnap_core.recognition.alignment import (
            align_face_5pt,
            compute_blur_variance,
            validate_face_geometry,
        )

        conf = self.selfie_detection_confidence if is_selfie else self.detection_confidence
        min_px = self.selfie_min_face_size_px if is_selfie else self.min_face_size_px
        raw_faces = self.detector.detect(image_bgr, min_confidence=conf)
        h_img, w_img = image_bgr.shape[:2]

        processed: list[DetectedFace] = []
        for face in raw_faces:
            x, y, w, h = face.bbox
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(w_img, x + w), min(h_img, y + h)
            crop = image_bgr[y0:y1, x0:x1]
            blur = compute_blur_variance(crop) if crop.size > 0 else 0.0
            face.blur_score = blur

            ok, reason = validate_face_geometry(
                bbox=face.bbox,
                landmarks_5=face.landmarks_5,
                image_shape=(h_img, w_img),
                min_size_px=min_px,
                blur_score=blur,
                min_blur_variance=self.min_blur_variance,
            )
            face.is_usable = ok
            face.rejection_reason = reason
            if ok:
                face.aligned_crop = align_face_5pt(image_bgr, face.landmarks_5)
            if not only_usable or face.is_usable:
                processed.append(face)
        return processed

    def generate_embedding(self, aligned_face_bgr: np.ndarray) -> np.ndarray:
        """Generate a single L2-normalized embedding vector."""
        embs = self.embedder.embed_batch([aligned_face_bgr])
        return embs[0]

    def generate_embeddings_batch(self, aligned_faces_bgr: list[np.ndarray]) -> np.ndarray:
        """Generate L2-normalized embeddings for a batch of aligned crops."""
        if not aligned_faces_bgr:
            return np.empty((0, self.embedding_dim), dtype=np.float32)
        return self.embedder.embed_batch(aligned_faces_bgr)

    def index_image(
        self,
        image_bgr: np.ndarray,
        photo_id: str,
        vector_store: FaissVectorStore,
        *,
        start_ref_id: int,
    ) -> list[tuple[DetectedFace, int, np.ndarray]]:
        """Detect usable faces, embed them in one batch, and insert into FAISS store."""
        usable = self.detect_faces(image_bgr, is_selfie=False, only_usable=True)
        if not usable:
            return []
        crops = [f.aligned_crop for f in usable if f.aligned_crop is not None]
        embeddings = self.generate_embeddings_batch(crops)
        ref_ids = [start_ref_id + i for i in range(len(usable))]
        vector_store.add_vectors(ref_ids, embeddings, [photo_id] * len(usable))
        return [(face, ref_id, emb) for face, ref_id, emb in zip(usable, ref_ids, embeddings)]

    def search_by_embedding(
        self,
        embedding: np.ndarray,
        vector_store: FaissVectorStore,
        *,
        threshold: float = 0.42,
        top_k: int = 500,
    ) -> list[SearchMatch]:
        """Search FAISS and deduplicate by photo_id keeping best similarity score."""
        raw_hits = vector_store.search(embedding, top_k=top_k)
        best_by_photo: dict[str, SearchMatch] = {}
        for ref_id, photo_id, score in raw_hits:
            if score < threshold or not photo_id:
                continue
            existing = best_by_photo.get(photo_id)
            if existing is None or score > existing.similarity_score:
                best_by_photo[photo_id] = SearchMatch(
                    photo_id=photo_id,
                    similarity_score=float(score),
                    embedding_reference=int(ref_id),
                )
        return sorted(best_by_photo.values(), key=lambda m: m.similarity_score, reverse=True)

    def remove_photo(self, photo_id: str, vector_store: FaissVectorStore) -> int:
        """Remove all embeddings belonging to a photo from FAISS."""
        return vector_store.remove_photo(photo_id)

    def rebuild_index(
        self,
        event_id: str,
        metadata_store: SQLiteMetadataStore,
        vector_store: FaissVectorStore,
    ) -> int:
        """Rebuild an event's FAISS index cleanly from stored local/accessible photo files."""
        import cv2
        from packages.mysnap_core.db.models import BoundingBox, Face, IndexingStatus

        vector_store.reset()
        next_ref = 1
        indexed_faces = 0
        offset = 0
        while True:
            photos = metadata_store.list_photos(event_id, limit=200, offset=offset)
            if not photos:
                break
            offset += len(photos)
            for photo in photos:
                if not photo.local_path:
                    continue
                img = cv2.imread(photo.local_path)
                if img is None:
                    continue
                results = self.index_image(img, photo.id, vector_store, start_ref_id=next_ref)
                if results:
                    next_ref += len(results)
                    indexed_faces += len(results)
                    face_rows = [
                        Face(
                            photo_id=photo.id,
                            event_id=event_id,
                            bounding_box=BoundingBox(
                                x=f.bbox[0], y=f.bbox[1], width=f.bbox[2], height=f.bbox[3]
                            ),
                            embedding_reference=ref_id,
                            detection_quality=f.confidence,
                            blur_score=f.blur_score,
                        )
                        for f, ref_id, _ in results
                    ]
                    metadata_store.save_faces(face_rows)
                    metadata_store.update_photo_indexing(
                        photo.id, status=IndexingStatus.INDEXED, face_count=len(results)
                    )
        return indexed_faces
