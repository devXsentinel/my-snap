"""Normalized domain models for EventSnap AI."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    uid = uuid4().hex
    return f"{prefix}_{uid}" if prefix else uid


class EventStatus(str, Enum):
    DRAFT = "draft"
    INDEXING = "indexing"
    PAUSED = "paused"
    READY = "ready"
    FAILED = "failed"
    ARCHIVED = "archived"


class IndexingStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    INDEXED = "indexed"
    SKIPPED = "skipped"
    FAILED = "failed"


class SearchJobStatus(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class IndexVersionStatus(str, Enum):
    BUILDING = "building"
    VERIFIED = "verified"
    ACTIVE = "active"
    ROLLED_BACK = "rolled_back"
    ARCHIVED = "archived"


class DownloadJobStatus(str, Enum):
    QUEUED = "queued"
    BUILDING = "building"
    READY = "ready"
    FAILED = "failed"
    EXPIRED = "expired"


class BoundingBox(BaseModel):
    x: int
    y: int
    width: int
    height: int


class Event(BaseModel):
    id: str = Field(default_factory=lambda: new_id("evt"))
    name: str
    slug: str
    event_date: str
    status: EventStatus = EventStatus.DRAFT
    photo_count: int = 0
    indexed_face_count: int = 0
    index_version: Optional[str] = None
    similarity_threshold: float = 0.42
    retention_hours: int = 720
    source_type: str = "local"
    source_ref: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)


class Photo(BaseModel):
    id: str = Field(default_factory=lambda: new_id("pho"))
    event_id: str
    original_filename: str
    drive_file_id: Optional[str] = None
    r2_object_key: Optional[str] = None
    local_path: Optional[str] = None
    content_hash: str
    width: int = 0
    height: int = 0
    file_size: int = 0
    thumbnail_key: Optional[str] = None
    indexing_status: IndexingStatus = IndexingStatus.PENDING
    face_count: int = 0
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class Face(BaseModel):
    id: str = Field(default_factory=lambda: new_id("fac"))
    photo_id: str
    event_id: str
    bounding_box: BoundingBox
    embedding_reference: int  # 64-bit positive FAISS IDMap2 key
    detection_quality: float
    blur_score: float = 0.0
    created_at: datetime = Field(default_factory=utc_now)


class GuestSession(BaseModel):
    id: str = Field(default_factory=lambda: new_id("ses"))
    event_id: str
    consent_timestamp: datetime
    consent_ip_hash: Optional[str] = None
    expires_at: datetime
    created_at: datetime = Field(default_factory=utc_now)


class SearchJob(BaseModel):
    id: str = Field(default_factory=lambda: new_id("job"))
    session_id: str
    event_id: str
    status: SearchJobStatus = SearchJobStatus.QUEUED
    idempotency_key: str
    submitted_at: datetime = Field(default_factory=utc_now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    match_count: int = 0


class SearchResult(BaseModel):
    id: str = Field(default_factory=lambda: new_id("res"))
    search_job_id: str
    photo_id: str
    similarity_score: float


class IndexVersion(BaseModel):
    id: str = Field(default_factory=lambda: new_id("idx"))
    event_id: str
    version: str
    artifact_location: str
    checksum: str
    model_version: str
    face_count: int = 0
    created_at: datetime = Field(default_factory=utc_now)
    status: IndexVersionStatus = IndexVersionStatus.BUILDING


class DownloadJob(BaseModel):
    id: str = Field(default_factory=lambda: new_id("zip"))
    session_id: str
    event_id: str
    photo_ids: list[str]
    status: DownloadJobStatus = DownloadJobStatus.QUEUED
    zip_object_key: Optional[str] = None
    file_size: int = 0
    expires_at: Optional[datetime] = None
    error_message: Optional[str] = None
    created_at: datetime = Field(default_factory=utc_now)
    completed_at: Optional[datetime] = None


class AuditLogEntry(BaseModel):
    id: str = Field(default_factory=lambda: new_id("aud"))
    actor_type: str  # "admin" | "guest" | "system"
    actor_id: str
    event_id: Optional[str] = None
    action: str
    details_json: str = "{}"
    created_at: datetime = Field(default_factory=utc_now)
