"""Asynchronous expiring ZIP archive builder for bulk original downloads."""

from __future__ import annotations

import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from typing import Optional

from packages.eventsnap_core.config import Settings
from packages.eventsnap_core.db.base import MetadataStore
from packages.eventsnap_core.db.models import DownloadJob, DownloadJobStatus, utc_now
from packages.eventsnap_core.logging_setup import get_logger
from packages.eventsnap_core.storage.base import ObjectStore

logger = get_logger(__name__)


class ZipDownloadManager:
    """Builds expiring ZIP archives of authorized original event photos asynchronously."""

    def __init__(
        self,
        *,
        settings: Settings,
        metadata_store: MetadataStore,
        object_store: ObjectStore,
        max_workers: int = 4,
    ) -> None:
        self.settings = settings
        self.db = metadata_store
        self.storage = object_store
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="zip-builder")
        self._progress: dict[str, tuple[int, int]] = {}
        self._lock = threading.Lock()

    def get_progress(self, job_id: str) -> tuple[int, int]:
        with self._lock:
            return self._progress.get(job_id, (0, 0))

    def submit_zip_job(self, job: DownloadJob) -> DownloadJob:
        self.db.create_download_job(job)
        with self._lock:
            self._progress[job.id] = (0, len(job.photo_ids))
        self._pool.submit(self._build_zip, job)
        return job

    def _build_zip(self, job: DownloadJob) -> None:
        self.db.update_download_job(job.id, status=DownloadJobStatus.BUILDING.value)
        tmp_zip: Optional[Path] = None
        try:
            tmp_dir = self.settings.temp_dir / "zips"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_zip = tmp_dir / f"{job.id}.zip"

            total = len(job.photo_ids)
            used_names: set[str] = set()
            with zipfile.ZipFile(tmp_zip, mode="w", compression=zipfile.ZIP_STORED) as zf:
                for idx, pid in enumerate(job.photo_ids, start=1):
                    photo = self.db.get_photo(pid)
                    if not photo:
                        continue
                    raw_bytes: Optional[bytes] = None
                    if photo.r2_object_key and self.storage.exists(photo.r2_object_key):
                        raw_bytes = self.storage.get_bytes(photo.r2_object_key)
                    elif photo.local_path and Path(photo.local_path).is_file():
                        raw_bytes = Path(photo.local_path).read_bytes()
                    if raw_bytes is None:
                        continue

                    arcname = photo.original_filename
                    if arcname in used_names:
                        stem = Path(arcname).stem
                        suffix = Path(arcname).suffix
                        arcname = f"{stem}_{photo.id[-6:]}{suffix}"
                    used_names.add(arcname)
                    zf.writestr(arcname, raw_bytes)
                    with self._lock:
                        self._progress[job.id] = (idx, total)

            zip_key = f"downloads/{job.event_id}/{job.id}.zip"
            self.storage.put_file(zip_key, tmp_zip, content_type="application/zip")
            file_size = tmp_zip.stat().st_size
            expires_at = (utc_now() + timedelta(seconds=self.settings.zip_ttl_seconds)).isoformat()
            self.db.update_download_job(
                job.id,
                status=DownloadJobStatus.READY.value,
                zip_object_key=zip_key,
                file_size=file_size,
                expires_at=expires_at,
            )
            self.db.record_download_event(job.session_id, job.event_id, None, "zip_bulk")
        except Exception as exc:
            logger.exception("Failed building ZIP archive %s", job.id)
            self.db.update_download_job(
                job.id,
                status=DownloadJobStatus.FAILED.value,
                error_message=str(exc),
            )
        finally:
            if tmp_zip and tmp_zip.exists():
                try:
                    tmp_zip.unlink()
                except Exception:
                    pass
