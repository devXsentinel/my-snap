"""Abstract metadata repository interface for EventSnap AI."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from packages.eventsnap_core.db.models import (
    AuditLogEntry,
    DownloadJob,
    Event,
    EventStatus,
    Face,
    GuestSession,
    IndexingStatus,
    IndexVersion,
    IndexVersionStatus,
    Photo,
    SearchJob,
    SearchJobStatus,
    SearchResult,
)


class MetadataStore(ABC):
    """Modular metadata persistence interface (SQLite locally, DynamoDB in cloud)."""

    # --- Events ---
    @abstractmethod
    def create_event(self, event: Event) -> Event: ...

    @abstractmethod
    def get_event(self, event_id: str) -> Optional[Event]: ...

    @abstractmethod
    def get_event_by_slug(self, slug: str) -> Optional[Event]: ...

    @abstractmethod
    def list_events(self) -> list[Event]: ...

    @abstractmethod
    def update_event(
        self,
        event_id: str,
        *,
        name: Optional[str] = None,
        event_date: Optional[str] = None,
        status: Optional[EventStatus] = None,
        photo_count: Optional[int] = None,
        indexed_face_count: Optional[int] = None,
        index_version: Optional[str] = None,
        similarity_threshold: Optional[float] = None,
        retention_hours: Optional[int] = None,
        source_type: Optional[str] = None,
        source_ref: Optional[str] = None,
    ) -> Optional[Event]: ...

    @abstractmethod
    def delete_event(self, event_id: str) -> bool: ...

    # --- Photos & Faces ---
    @abstractmethod
    def upsert_photo(self, photo: Photo) -> tuple[Photo, bool]:
        """Insert photo or return existing deduplicated photo. Returns (photo, created)."""
        ...

    @abstractmethod
    def get_photo(self, photo_id: str) -> Optional[Photo]: ...

    @abstractmethod
    def list_photos(
        self,
        event_id: str,
        *,
        status: Optional[IndexingStatus] = None,
        search: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Photo]: ...

    @abstractmethod
    def count_photos_by_status(self, event_id: str) -> dict[str, int]: ...

    @abstractmethod
    def update_photo_indexing(
        self,
        photo_id: str,
        *,
        status: IndexingStatus,
        face_count: int = 0,
        width: Optional[int] = None,
        height: Optional[int] = None,
        file_size: Optional[int] = None,
        thumbnail_key: Optional[str] = None,
        r2_object_key: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None: ...

    @abstractmethod
    def reset_failed_photos(self, event_id: str) -> int: ...

    @abstractmethod
    def delete_photo(self, photo_id: str) -> bool: ...

    @abstractmethod
    def save_faces(self, faces: list[Face]) -> None: ...

    @abstractmethod
    def get_faces_for_photo(self, photo_id: str) -> list[Face]: ...

    @abstractmethod
    def get_photo_id_by_embedding_ref(
        self, event_id: str, embedding_reference: int
    ) -> Optional[str]: ...

    @abstractmethod
    def get_max_embedding_ref(self, event_id: str) -> int: ...

    # --- Guest Sessions, Search Jobs & Results ---
    @abstractmethod
    def create_guest_session(self, session: GuestSession) -> GuestSession: ...

    @abstractmethod
    def get_guest_session(self, session_id: str) -> Optional[GuestSession]: ...

    @abstractmethod
    def create_or_get_search_job(self, job: SearchJob) -> tuple[SearchJob, bool]: ...

    @abstractmethod
    def get_search_job(self, job_id: str) -> Optional[SearchJob]: ...

    @abstractmethod
    def update_search_job(
        self,
        job_id: str,
        *,
        status: SearchJobStatus,
        match_count: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None: ...

    @abstractmethod
    def save_search_results(self, job_id: str, results: list[SearchResult]) -> None: ...

    @abstractmethod
    def get_search_results_with_photos(
        self, job_id: str, *, limit: int = 200, offset: int = 0
    ) -> list[tuple[SearchResult, Photo]]: ...

    # --- Index Versions ---
    @abstractmethod
    def save_index_version(self, idx: IndexVersion) -> IndexVersion: ...

    @abstractmethod
    def list_index_versions(self, event_id: str) -> list[IndexVersion]: ...

    @abstractmethod
    def activate_index_version(self, event_id: str, version: str) -> Optional[IndexVersion]: ...

    # --- Download Jobs & Telemetry ---
    @abstractmethod
    def create_download_job(self, job: DownloadJob) -> DownloadJob: ...

    @abstractmethod
    def get_download_job(self, job_id: str) -> Optional[DownloadJob]: ...

    @abstractmethod
    def update_download_job(
        self,
        job_id: str,
        *,
        status: str,
        zip_object_key: Optional[str] = None,
        file_size: Optional[int] = None,
        expires_at: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None: ...

    @abstractmethod
    def record_download_event(
        self, session_id: str, event_id: str, photo_id: Optional[str], download_type: str
    ) -> None: ...

    # --- Audit & Admin Telemetry ---
    @abstractmethod
    def append_audit_log(self, entry: AuditLogEntry) -> None: ...

    @abstractmethod
    def list_audit_logs(
        self, event_id: Optional[str] = None, limit: int = 50
    ) -> list[AuditLogEntry]: ...

    @abstractmethod
    def get_admin_analytics(self, event_id: Optional[str] = None) -> dict[str, Any]: ...
