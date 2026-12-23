"""Local-to-Cloud synchronization service (R2 originals/thumbnails + FAISS bundle + metadata)."""

from __future__ import annotations

import mimetypes
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

import httpx

from packages.mysnap_core.config import Settings, get_settings
from packages.mysnap_core.db.models import AuditLogEntry, EventStatus, IndexingStatus
from packages.mysnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.mysnap_core.index.bundle import IndexBundleManager
from packages.mysnap_core.index.faiss_store import FaissVectorStore
from packages.mysnap_core.storage.base import ObjectStore
from services.local_indexer.thumbnails import generate_webp_thumbnail, validate_and_decode_image


@dataclass(slots=True)
class SyncResult:
    event_id: str
    uploaded_originals: int
    uploaded_thumbnails: int
    skipped_existing: int
    failed_uploads: int
    index_version: Optional[str]
    checksum: Optional[str]


class CloudSyncService:
    """Synchronizes indexed photos, thumbnails, and versioned FAISS bundles to cloud storage."""

    def __init__(
        self,
        *,
        settings: Optional[Settings] = None,
        metadata_store: SQLiteMetadataStore,
        object_store: ObjectStore,
    ) -> None:
        self.settings = settings or get_settings()
        self.db = metadata_store
        self.storage = object_store

    def _ensure_thumbnail_uploaded(self, photo) -> int:
        """Upload cached local thumbnail or regenerate from local_path if missing in cloud store."""
        thumb_key = photo.thumbnail_key or f"thumbnails/{photo.event_id}/{photo.id}.webp"
        if self.storage.exists(thumb_key):
            return 0
        cached_thumb = self.settings.local_objects_dir / thumb_key
        if cached_thumb.is_file():
            self.storage.put_file(thumb_key, cached_thumb, content_type="image/webp")
            return 1
        if photo.local_path and Path(photo.local_path).is_file():
            bgr, _, _ = validate_and_decode_image(Path(photo.local_path))
            thumb_bytes = generate_webp_thumbnail(
                bgr,
                max_size=self.settings.thumbnail_max_size,
                quality=self.settings.thumbnail_quality,
            )
            self.storage.put_bytes(thumb_key, thumb_bytes, content_type="image/webp")
            return 1
        return 0

    def sync_event(
        self,
        event_id: str,
        *,
        model_version: str,
        concurrency: int = 8,
        remote_api_url: Optional[str] = None,
        admin_token: Optional[str] = None,
        progress_cb: Optional[Callable[[int, int], None]] = None,
    ) -> SyncResult:
        event = self.db.get_event(event_id)
        if not event:
            raise ValueError(f"Event {event_id} not found")

        photos = self.db.list_photos(event_id, status=IndexingStatus.INDEXED, limit=200_000)
        uploaded = 0
        uploaded_thumbs = 0
        skipped = 0
        failed = 0
        total = len(photos)

        def upload_one(idx_photo):
            idx, photo = idx_photo
            thumb_uploaded = 0
            try:
                thumb_uploaded = self._ensure_thumbnail_uploaded(photo)
            except Exception:
                pass

            key = (
                photo.r2_object_key
                or f"originals/{event_id}/{photo.id}{Path(photo.local_path or '.jpg').suffix.lower() or '.jpg'}"
            )
            if self.storage.exists(key):
                status = "skipped"
            elif photo.local_path and Path(photo.local_path).is_file():
                ctype, _ = mimetypes.guess_type(photo.local_path)
                self.storage.put_file(key, Path(photo.local_path), content_type=ctype or "image/jpeg")
                status = "uploaded"
            else:
                status = "failed"
            if progress_cb:
                progress_cb(idx + 1, total)
            return status, thumb_uploaded

        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            for outcome, thumb_inc in pool.map(upload_one, enumerate(photos)):
                uploaded_thumbs += thumb_inc
                if outcome == "uploaded":
                    uploaded += 1
                elif outcome == "skipped":
                    skipped += 1
                else:
                    failed += 1

        work_dir = self.settings.index_dir / event_id / "working"
        index_version = None
        checksum = None
        if (work_dir / "faces.faiss").is_file():
            vector_store = FaissVectorStore.load(work_dir)
            bundle_mgr = IndexBundleManager(
                local_index_dir=self.settings.index_dir,
                object_store=self.storage,
                metadata_store=self.db,
            )
            ver = bundle_mgr.export_and_publish(
                event_id=event_id,
                vector_store=vector_store,
                model_version=model_version,
                activate=True,
            )
            index_version = ver.version
            checksum = ver.checksum

        # Optionally push metadata manifest to remote cloud FastAPI admin endpoint
        if remote_api_url and admin_token:
            self._push_remote_manifest(
                remote_api_url=remote_api_url.rstrip("/"),
                admin_token=admin_token,
                event_id=event_id,
                index_version=index_version,
            )

        self.db.update_event(event_id, status=EventStatus.READY)
        self.db.append_audit_log(
            AuditLogEntry(
                actor_type="admin",
                actor_id="cloud_sync",
                event_id=event_id,
                action="cloud_sync_completed",
                details_json=(
                    f'{{"uploaded_originals": {uploaded}, "uploaded_thumbnails": {uploaded_thumbs}, '
                    f'"skipped": {skipped}, "failed": {failed}, "version": "{index_version or ""}"}}'
                ),
            )
        )
        return SyncResult(
            event_id=event_id,
            uploaded_originals=uploaded,
            uploaded_thumbnails=uploaded_thumbs,
            skipped_existing=skipped,
            failed_uploads=failed,
            index_version=index_version,
            checksum=checksum,
        )

    def _push_remote_manifest(
        self,
        *,
        remote_api_url: str,
        admin_token: str,
        event_id: str,
        index_version: Optional[str],
    ) -> None:
        event = self.db.get_event(event_id)
        if not event:
            return
        photos = self.db.list_photos(event_id, limit=200_000)
        versions = self.db.list_index_versions(event_id)
        payload = {
            "event": event.model_dump(mode="json"),
            "photos": [p.model_dump(mode="json") for p in photos],
            "index_versions": [v.model_dump(mode="json") for v in versions],
            "active_version": index_version,
        }
        headers = {"Authorization": f"Bearer {admin_token}"}
        with httpx.Client(timeout=120.0) as client:
            resp = client.post(
                f"{remote_api_url}/api/v1/admin/events/{event_id}/sync-manifest",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
