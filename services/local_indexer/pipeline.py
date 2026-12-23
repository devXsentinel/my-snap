"""Resumable, bounded-memory local indexing pipeline with live hardware telemetry."""

from __future__ import annotations

import gc
import mimetypes
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional

import numpy as np
import psutil

from packages.eventsnap_core.config import Settings, get_settings
from packages.eventsnap_core.db.models import (
    AuditLogEntry,
    BoundingBox,
    EventStatus,
    Face,
    IndexingStatus,
    Photo,
)
from packages.eventsnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.eventsnap_core.index.bundle import IndexBundleManager
from packages.eventsnap_core.index.faiss_store import FaissVectorStore
from packages.eventsnap_core.logging_setup import get_logger
from packages.eventsnap_core.recognition.base import DetectedFace, FaceRecognitionService
from packages.eventsnap_core.storage.base import ObjectStore
from services.local_indexer.local_source import SourcePhoto
from services.local_indexer.thumbnails import (
    compute_file_sha256,
    generate_webp_thumbnail,
    validate_and_decode_image,
)

logger = get_logger(__name__)


@dataclass(slots=True)
class IndexingProgress:
    event_id: str
    run_id: str
    status: str  # running | paused | cancelled | completed | failed
    total_discovered: int
    processed_images: int
    remaining_images: int
    detected_faces: int
    skipped_images: int
    failed_images: int
    current_batch: int
    images_per_sec: float
    eta_seconds: Optional[float]
    cpu_percent: float
    ram_used_mb: float
    gpu_util_percent: Optional[float]
    gpu_mem_used_mb: Optional[float]
    model_version: str
    index_version: Optional[str]


def _read_gpu_stats() -> tuple[Optional[float], Optional[float]]:
    try:
        import pynvml

        pynvml.nvmlInit()
        handle = pynvml.nvmlDeviceGetHandleByIndex(0)
        util = pynvml.nvmlDeviceGetUtilizationRates(handle)
        mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
        return float(util.gpu), round(mem.used / (1024 * 1024), 1)
    except Exception:
        return None, None


@dataclass(slots=True)
class _PreparedPhoto:
    source: SourcePhoto
    photo: Photo
    image_bgr: Optional[np.ndarray] = None
    thumb_bytes: Optional[bytes] = None
    error: Optional[str] = None
    skipped: bool = False


class LocalIndexingPipeline:
    """Processes large event photo collections in bounded batches with pause/resume/cancel."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        metadata_store: SQLiteMetadataStore,
        object_store: ObjectStore,
        recognition: FaceRecognitionService,
    ) -> None:
        self.settings = settings or get_settings()
        self.db = metadata_store
        self.storage = object_store
        self.recognition = recognition

        self._pause_event = threading.Event()
        self._pause_event.set()  # set = running, clear = paused
        self._cancel_event = threading.Event()
        self._lock = threading.Lock()
        self._latest_progress: Optional[IndexingProgress] = None

    def pause(self) -> None:
        self._pause_event.clear()

    def resume(self) -> None:
        self._pause_event.set()

    def cancel(self) -> None:
        self._cancel_event.set()
        self._pause_event.set()

    @property
    def latest_progress(self) -> Optional[IndexingProgress]:
        with self._lock:
            return self._latest_progress

    def _prepare_one(
        self,
        event_id: str,
        src: SourcePhoto,
        *,
        upload_originals: bool = False,
    ) -> _PreparedPhoto:
        """Hash, deduplicate, validate, decode, and generate thumbnail on worker thread."""
        try:
            content_hash = compute_file_sha256(src.local_path)
            photo_candidate = Photo(
                event_id=event_id,
                original_filename=src.filename,
                drive_file_id=src.drive_file_id,
                local_path=str(src.local_path),
                content_hash=content_hash,
                file_size=src.file_size,
                indexing_status=IndexingStatus.PENDING,
            )
            photo, created = self.db.upsert_photo(photo_candidate)
            if not created and photo.indexing_status == IndexingStatus.INDEXED:
                return _PreparedPhoto(source=src, photo=photo, skipped=True)

            image_bgr, width, height = validate_and_decode_image(src.local_path)
            thumb_bytes = generate_webp_thumbnail(
                image_bgr,
                max_size=self.settings.thumbnail_max_size,
                quality=self.settings.thumbnail_quality,
            )
            ext = src.local_path.suffix.lower() or ".jpg"
            r2_key = f"originals/{event_id}/{photo.id}{ext}"
            thumb_key = f"thumbnails/{event_id}/{photo.id}.webp"
            self.storage.put_bytes(thumb_key, thumb_bytes, content_type="image/webp")

            if upload_originals and not self.storage.exists(r2_key):
                ctype, _ = mimetypes.guess_type(str(src.local_path))
                self.storage.put_file(r2_key, src.local_path, content_type=ctype or "image/jpeg")

            photo.width = width
            photo.height = height
            photo.r2_object_key = r2_key
            photo.thumbnail_key = thumb_key
            return _PreparedPhoto(
                source=src,
                photo=photo,
                image_bgr=image_bgr,
                thumb_bytes=thumb_bytes,
            )
        except Exception as exc:
            err_photo = Photo(
                event_id=event_id,
                original_filename=src.filename,
                drive_file_id=src.drive_file_id,
                local_path=str(src.local_path),
                content_hash=f"err_{src.filename}_{src.file_size}",
                file_size=src.file_size,
                indexing_status=IndexingStatus.FAILED,
                error_message=str(exc),
            )
            persisted, _ = self.db.upsert_photo(err_photo)
            self.db.update_photo_indexing(
                persisted.id, status=IndexingStatus.FAILED, error_message=str(exc)
            )
            return _PreparedPhoto(source=src, photo=persisted, error=str(exc))

    def _load_or_init_vector_store(self, event_id: str) -> FaissVectorStore:
        work_dir = self.settings.index_dir / event_id / "working"
        if (work_dir / "faces.faiss").is_file() and (work_dir / "face_map.json").is_file():
            store = FaissVectorStore.load(work_dir)
            if store.dim == self.recognition.embedding_dim:
                return store
        return FaissVectorStore(dim=self.recognition.embedding_dim, index_type="flat")

    @staticmethod
    def _iter_batches(sources: Iterable[SourcePhoto], batch_size: int) -> Iterator[list[SourcePhoto]]:
        it = iter(sources)
        while True:
            chunk = list(islice(it, batch_size))
            if not chunk:
                break
            yield chunk

    def _safe_cleanup_cached_file(self, item: _PreparedPhoto, cleanup_cache_dir: Optional[Path]) -> None:
        """Delete temporary Drive cache files only after confirming object upload."""
        if not cleanup_cache_dir:
            return
        local_path = item.source.local_path.resolve()
        cache_root = cleanup_cache_dir.resolve()
        if not str(local_path).startswith(str(cache_root)):
            return
        r2_key = item.photo.r2_object_key
        if r2_key and self.storage.exists(r2_key) and local_path.is_file():
            try:
                local_path.unlink()
            except OSError:
                pass

    def run(
        self,
        *,
        event_id: str,
        sources: Iterable[SourcePhoto],
        total_hint: Optional[int] = None,
        progress_callback: Optional[Callable[[IndexingProgress], None]] = None,
        publish_bundle: bool = True,
        upload_originals: bool = False,
        cleanup_cache_dir: Optional[Path] = None,
    ) -> IndexingProgress:
        """Execute bounded-concurrency batch indexing and export a versioned FAISS bundle."""
        self._cancel_event.clear()
        self._pause_event.set()

        event = self.db.get_event(event_id)
        if not event:
            raise ValueError(f"Event {event_id} not found")

        self.db.update_event(event_id, status=EventStatus.INDEXING)
        vector_store = self._load_or_init_vector_store(event_id)
        work_dir = self.settings.index_dir / event_id / "working"
        next_ref = self.db.get_max_embedding_ref(event_id) + 1

        total = total_hint if total_hint is not None else 0
        run_id = self.db.create_indexing_run(event_id, total, self.recognition.model_version)

        processed = 0
        detected_faces_total = 0
        skipped_total = 0
        failed_total = 0
        batch_num = 0
        t0 = time.perf_counter()

        def emit(status: str, index_ver: Optional[str] = None) -> IndexingProgress:
            elapsed = max(0.001, time.perf_counter() - t0)
            ips = round(processed / elapsed, 2)
            remaining = max(0, total - processed)
            eta = round(remaining / ips, 1) if ips > 0.05 else None
            gpu_util, gpu_mem = _read_gpu_stats()
            snap = IndexingProgress(
                event_id=event_id,
                run_id=run_id,
                status=status,
                total_discovered=total,
                processed_images=processed,
                remaining_images=remaining,
                detected_faces=detected_faces_total,
                skipped_images=skipped_total,
                failed_images=failed_total,
                current_batch=batch_num,
                images_per_sec=ips,
                eta_seconds=eta,
                cpu_percent=psutil.cpu_percent(interval=None),
                ram_used_mb=round(psutil.Process().memory_info().rss / (1024 * 1024), 1),
                gpu_util_percent=gpu_util,
                gpu_mem_used_mb=gpu_mem,
                model_version=self.recognition.model_version,
                index_version=index_ver,
            )
            with self._lock:
                self._latest_progress = snap
            if progress_callback:
                progress_callback(snap)
            return snap

        batch_size = self.settings.index_batch_size
        try:
            with ThreadPoolExecutor(max_workers=self.settings.index_concurrency) as pool:
                for chunk in self._iter_batches(sources, batch_size):
                    # Respect pause & cancel
                    while not self._pause_event.is_set():
                        self.db.update_event(event_id, status=EventStatus.PAUSED)
                        self.db.update_indexing_run(run_id, status="paused")
                        emit("paused")
                        time.sleep(0.25)
                        if self._cancel_event.is_set():
                            break
                    if self._cancel_event.is_set():
                        self.db.update_event(event_id, status=EventStatus.PAUSED)
                        self.db.update_indexing_run(
                            run_id,
                            status="cancelled",
                            processed_count=processed,
                            indexed_faces_count=detected_faces_total,
                            skipped_count=skipped_total,
                            failed_count=failed_total,
                            current_batch=batch_num,
                        )
                        vector_store.save(work_dir)
                        return emit("cancelled")

                    batch_num += 1
                    if total_hint is None:
                        total += len(chunk)
                    prepared_items = list(
                        pool.map(
                            lambda s: self._prepare_one(
                                event_id, s, upload_originals=upload_originals
                            ),
                            chunk,
                        )
                    )

                    # Detect faces across the batch and accumulate aligned crops for batched GPU inference
                    batch_crops: list[np.ndarray] = []
                    crop_owners: list[tuple[_PreparedPhoto, DetectedFace]] = []

                    for item in prepared_items:
                        if item.skipped:
                            skipped_total += 1
                            processed += 1
                            continue
                        if item.error or item.image_bgr is None:
                            failed_total += 1
                            processed += 1
                            continue

                        usable_faces = self.recognition.detect_faces(
                            item.image_bgr, is_selfie=False, only_usable=True
                        )
                        if not usable_faces:
                            self.db.update_photo_indexing(
                                item.photo.id,
                                status=IndexingStatus.INDEXED,
                                face_count=0,
                                width=item.photo.width,
                                height=item.photo.height,
                                file_size=item.photo.file_size,
                                thumbnail_key=item.photo.thumbnail_key,
                                r2_object_key=item.photo.r2_object_key,
                            )
                            processed += 1
                        else:
                            for face in usable_faces:
                                if face.aligned_crop is not None:
                                    batch_crops.append(face.aligned_crop)
                                    crop_owners.append((item, face))

                    if batch_crops:
                        embeddings = self.recognition.generate_embeddings_batch(batch_crops)
                        ref_ids = [next_ref + idx for idx in range(len(batch_crops))]
                        next_ref += len(batch_crops)
                        photo_ids = [owner[0].photo.id for owner in crop_owners]
                        vector_store.add_vectors(ref_ids, embeddings, photo_ids)

                        faces_by_photo: dict[str, list[Face]] = {}
                        prepared_by_photo: dict[str, _PreparedPhoto] = {}
                        for (item, det_face), ref_id in zip(crop_owners, ref_ids):
                            prepared_by_photo[item.photo.id] = item
                            faces_by_photo.setdefault(item.photo.id, []).append(
                                Face(
                                    photo_id=item.photo.id,
                                    event_id=event_id,
                                    bounding_box=BoundingBox(
                                        x=det_face.bbox[0],
                                        y=det_face.bbox[1],
                                        width=det_face.bbox[2],
                                        height=det_face.bbox[3],
                                    ),
                                    embedding_reference=ref_id,
                                    detection_quality=det_face.confidence,
                                    blur_score=det_face.blur_score,
                                )
                            )

                        all_face_rows: list[Face] = []
                        for pid, frows in faces_by_photo.items():
                            all_face_rows.extend(frows)
                            item = prepared_by_photo[pid]
                            self.db.update_photo_indexing(
                                pid,
                                status=IndexingStatus.INDEXED,
                                face_count=len(frows),
                                width=item.photo.width,
                                height=item.photo.height,
                                file_size=item.photo.file_size,
                                thumbnail_key=item.photo.thumbnail_key,
                                r2_object_key=item.photo.r2_object_key,
                            )
                            detected_faces_total += len(frows)
                            processed += 1
                        self.db.save_faces(all_face_rows)

                    # Clean up Drive cache files if enabled and original is verified in object store
                    if cleanup_cache_dir:
                        for item in prepared_items:
                            if not item.error:
                                self._safe_cleanup_cached_file(item, cleanup_cache_dir)

                    # Free raw decoded images immediately after batch completes
                    prepared_items.clear()
                    batch_crops.clear()
                    if batch_num % 10 == 0:
                        vector_store.save(work_dir)
                        gc.collect()

                    elapsed = max(0.001, time.perf_counter() - t0)
                    self.db.update_indexing_run(
                        run_id,
                        processed_count=processed,
                        indexed_faces_count=detected_faces_total,
                        skipped_count=skipped_total,
                        failed_count=failed_total,
                        current_batch=batch_num,
                        images_per_sec=round(processed / elapsed, 2),
                    )
                    emit("running")

            # Persist working index and update event counts
            vector_store.save(work_dir)
            counts = self.db.count_photos_by_status(event_id)
            self.db.update_event(
                event_id,
                photo_count=counts["total"],
                indexed_face_count=vector_store.ntotal,
            )

            published_ver: Optional[str] = None
            if publish_bundle and vector_store.ntotal >= 0:
                bundle_mgr = IndexBundleManager(
                    local_index_dir=self.settings.index_dir,
                    object_store=self.storage,
                    metadata_store=self.db,
                )
                idx_ver = bundle_mgr.export_and_publish(
                    event_id=event_id,
                    vector_store=vector_store,
                    model_version=self.recognition.model_version,
                    activate=True,
                )
                published_ver = idx_ver.version

            self.db.update_indexing_run(
                run_id,
                status="completed",
                processed_count=processed,
                indexed_faces_count=detected_faces_total,
                skipped_count=skipped_total,
                failed_count=failed_total,
                current_batch=batch_num,
                completed=True,
            )
            self.db.append_audit_log(
                AuditLogEntry(
                    actor_type="admin",
                    actor_id="local_indexer",
                    event_id=event_id,
                    action="indexing_completed",
                    details_json=(
                        f'{{"processed": {processed}, "faces": {detected_faces_total}, '
                        f'"failed": {failed_total}, "index_version": "{published_ver or ""}"}}'
                    ),
                )
            )
            return emit("completed", published_ver)
        except Exception as exc:
            logger.exception("Indexing pipeline failed for event %s", event_id)
            self.db.update_event(event_id, status=EventStatus.FAILED)
            self.db.update_indexing_run(run_id, status="failed", completed=True)
            raise exc
