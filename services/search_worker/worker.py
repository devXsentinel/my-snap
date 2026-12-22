"""Search worker consuming async search jobs, embedding selfies, and cleaning up immediately."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import cv2
import numpy as np

from packages.eventsnap_core.config import Settings, get_settings
from packages.eventsnap_core.db.base import MetadataStore
from packages.eventsnap_core.db.models import SearchJobStatus, SearchResult
from packages.eventsnap_core.db.store_factory import create_metadata_store
from packages.eventsnap_core.logging_setup import configure_logging, get_logger
from packages.eventsnap_core.recognition.base import FaceRecognitionService
from packages.eventsnap_core.recognition.factory import create_recognition_service
from packages.eventsnap_core.storage.base import ObjectStore
from packages.eventsnap_core.storage.r2_client import create_object_store
from services.api.queue import LocalSearchQueue, SQSSearchQueue, SearchQueue, SearchQueueMessage
from services.search_worker.index_manager import WorkerIndexManager

logger = get_logger(__name__)


class SearchWorker:
    """Concurrent search worker with idempotency, retries, and guaranteed selfie deletion."""

    def __init__(
        self,
        *,
        settings: Settings,
        metadata_store: MetadataStore,
        object_store: ObjectStore,
        queue: SearchQueue,
        recognition: FaceRecognitionService,
        concurrency: int = 4,
    ) -> None:
        self.settings = settings
        self.db = metadata_store
        self.storage = object_store
        self.queue = queue
        self.recognition = recognition
        self.concurrency = concurrency
        self.index_manager = WorkerIndexManager(
            local_index_dir=settings.index_dir,
            object_store=object_store,
            metadata_store=metadata_store,
            expected_model_version=recognition.model_version,
        )
        self._stop = threading.Event()
        self._started_at = time.monotonic()
        self._processed_jobs = 0
        self._failed_jobs = 0
        self._lock = threading.Lock()

    def process_message(self, msg: SearchQueueMessage) -> None:
        """Process a single SearchJob idempotently and delete the temporary selfie."""
        job = self.db.get_search_job(msg.job_id)
        if not job:
            logger.warning("Orphan search job %s ignored", msg.job_id)
            return
        if job.status == SearchJobStatus.COMPLETED:
            return  # Idempotent skip

        self.db.update_search_job(msg.job_id, status=SearchJobStatus.PROCESSING)
        try:
            selfie_bytes = self.storage.get_bytes(msg.selfie_object_key)
            arr = np.frombuffer(selfie_bytes, dtype=np.uint8)
            img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if img_bgr is None:
                raise ValueError("invalid_image: Could not decode selfie image")

            usable_faces = self.recognition.detect_faces(
                img_bgr, is_selfie=True, only_usable=True
            )
            if not usable_faces:
                raise ValueError(
                    "no_usable_face: No clear face found. Please upload a well-lit, front-facing selfie."
                )

            if len(usable_faces) > 1 and msg.selected_face_index is None:
                raise ValueError(
                    f"multiple_faces_detected:{len(usable_faces)}: Multiple faces found; please select one face."
                )

            idx = msg.selected_face_index if msg.selected_face_index is not None else 0
            if idx < 0 or idx >= len(usable_faces):
                idx = 0
            target_face = usable_faces[idx]
            if target_face.aligned_crop is None:
                raise ValueError("alignment_failed: Face could not be aligned cleanly")

            embedding = self.recognition.generate_embedding(target_face.aligned_crop)
            vector_store, _ = self.index_manager.get_index(msg.event_id)
            matches = self.recognition.search_by_embedding(
                embedding,
                vector_store,
                threshold=msg.similarity_threshold,
                top_k=self.settings.top_k_matches,
            )

            results = [
                SearchResult(
                    search_job_id=msg.job_id,
                    photo_id=m.photo_id,
                    similarity_score=round(m.similarity_score, 4),
                )
                for m in matches
            ]
            self.db.save_search_results(msg.job_id, results)
            self.db.update_search_job(
                msg.job_id,
                status=SearchJobStatus.COMPLETED,
                match_count=len(results),
            )
            with self._lock:
                self._processed_jobs += 1
        except ValueError as user_err:
            # Non-retryable validation failure (no face, multiple faces, unreadable image)
            self.db.update_search_job(
                msg.job_id,
                status=SearchJobStatus.FAILED,
                error_message=str(user_err),
            )
            with self._lock:
                self._failed_jobs += 1
            raise _PermanentJobError(str(user_err)) from user_err
        finally:
            # Strict privacy guarantee: never retain guest selfies after embedding attempt
            try:
                self.storage.delete(msg.selfie_object_key)
            except Exception:
                pass

    def _run_loop(self) -> None:
        while not self._stop.is_set():
            item = self.queue.receive(timeout_seconds=1)
            if item is None:
                continue
            msg, handle = item
            try:
                self.process_message(msg)
                self.queue.ack(handle)
            except _PermanentJobError:
                self.queue.ack(handle)
            except Exception as exc:
                logger.exception("Transient error on search job %s (attempt %s)", msg.job_id, msg.attempt)
                requeued = self.queue.fail_or_retry(msg, handle, max_attempts=3)
                if not requeued:
                    self.db.update_search_job(
                        msg.job_id,
                        status=SearchJobStatus.FAILED,
                        error_message=f"worker_error: {exc}",
                    )
                    with self._lock:
                        self._failed_jobs += 1
                else:
                    time.sleep(min(2.0, 0.25 * (2 ** msg.attempt)))

    def start_background(self) -> ThreadPoolExecutor:
        executor = ThreadPoolExecutor(max_workers=self.concurrency, thread_name_prefix="search-worker")
        for _ in range(self.concurrency):
            executor.submit(self._run_loop)
        return executor

    def stop(self) -> None:
        self._stop.set()

    def health(self) -> dict[str, object]:
        with self._lock:
            return {
                "status": "healthy" if not self._stop.is_set() else "stopping",
                "uptime_seconds": round(time.monotonic() - self._started_at, 1),
                "concurrency": self.concurrency,
                "processed_jobs": self._processed_jobs,
                "failed_jobs": self._failed_jobs,
                "model_version": self.recognition.model_version,
                "provider": self.recognition.embedder.execution_provider,
                "loaded_indexes": self.index_manager.loaded_summary(),
            }


class _PermanentJobError(Exception):
    pass


def main() -> None:
    configure_logging()
    cfg = get_settings()
    db = create_metadata_store(cfg)
    storage = create_object_store(cfg)
    recognition = create_recognition_service(cfg)
    if cfg.queue_backend == "sqs":
        queue = SQSSearchQueue(queue_url=cfg.sqs_queue_url, region_name=cfg.aws_region)
    else:
        queue = LocalSearchQueue()
    worker = SearchWorker(
        settings=cfg,
        metadata_store=db,
        object_store=storage,
        queue=queue,
        recognition=recognition,
        concurrency=4,
    )
    logger.info("Starting standalone EventSnap search worker (%s)", recognition.model_version)
    executor = worker.start_background()
    try:
        while True:
            time.sleep(1.0)
    except KeyboardInterrupt:
        worker.stop()
        executor.shutdown(wait=True)


if __name__ == "__main__":
    main()
