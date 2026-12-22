"""AWS DynamoDB implementation of MetadataStore for low-ops cloud serving."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Optional

import boto3
from boto3.dynamodb.conditions import Key

from packages.eventsnap_core.db.base import MetadataStore
from packages.eventsnap_core.db.models import (
    AuditLogEntry,
    DownloadJob,
    DownloadJobStatus,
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
    new_id,
    utc_now,
)


def _to_dynamo(obj: Any) -> Any:
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _to_dynamo(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, list):
        return [_to_dynamo(v) for v in obj]
    return obj


class DynamoDBMetadataStore(MetadataStore):
    """Cloud DynamoDB repository matching the MetadataStore contract.

    Uses prefixed tables:
      - `{prefix}events` (PK: id, GSI: slug-index)
      - `{prefix}photos` (PK: id, GSI: event_id-index)
      - `{prefix}sessions` (PK: id)
      - `{prefix}jobs` (PK: id, GSI: session_idem-index)
      - `{prefix}results` (PK: search_job_id, SK: id)
      - `{prefix}index_versions` (PK: event_id, SK: version)
      - `{prefix}downloads` (PK: id)
      - `{prefix}audit` (PK: id)
    """

    def __init__(self, region_name: str, table_prefix: str) -> None:
        self._ddb = boto3.resource("dynamodb", region_name=region_name)
        self._prefix = table_prefix

    def _t(self, suffix: str):
        return self._ddb.Table(f"{self._prefix}{suffix}")

    def create_event(self, event: Event) -> Event:
        self._t("events").put_item(Item=_to_dynamo(event.model_dump(mode="json")))
        return event

    def get_event(self, event_id: str) -> Optional[Event]:
        resp = self._t("events").get_item(Key={"id": event_id})
        item = resp.get("Item")
        return Event.model_validate(item) if item else None

    def get_event_by_slug(self, slug: str) -> Optional[Event]:
        resp = self._t("events").query(
            IndexName="slug-index",
            KeyConditionExpression=Key("slug").eq(slug),
            Limit=1,
        )
        items = resp.get("Items", [])
        return Event.model_validate(items[0]) if items else None

    def list_events(self) -> list[Event]:
        items = self._t("events").scan().get("Items", [])
        events = [Event.model_validate(i) for i in items]
        return sorted(events, key=lambda e: e.created_at, reverse=True)

    def update_event(self, event_id: str, **kwargs: Any) -> Optional[Event]:
        clean = {k: (v.value if hasattr(v, "value") else v) for k, v in kwargs.items() if v is not None}
        if not clean:
            return self.get_event(event_id)
        expr_parts = [f"#{k} = :{k}" for k in clean]
        names = {f"#{k}": k for k in clean}
        values = {f":{k}": _to_dynamo(v) for k, v in clean.items()}
        resp = self._t("events").update_item(
            Key={"id": event_id},
            UpdateExpression="SET " + ", ".join(expr_parts),
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
            ReturnValues="ALL_NEW",
        )
        attrs = resp.get("Attributes")
        return Event.model_validate(attrs) if attrs else None

    def delete_event(self, event_id: str) -> bool:
        self._t("events").delete_item(Key={"id": event_id})
        return True

    def upsert_photo(self, photo: Photo) -> tuple[Photo, bool]:
        existing = self.get_photo(photo.id)
        if existing:
            return existing, False
        self._t("photos").put_item(Item=_to_dynamo(photo.model_dump(mode="json")))
        return photo, True

    def get_photo(self, photo_id: str) -> Optional[Photo]:
        item = self._t("photos").get_item(Key={"id": photo_id}).get("Item")
        return Photo.model_validate(item) if item else None

    def list_photos(
        self,
        event_id: str,
        *,
        status: Optional[IndexingStatus] = None,
        search: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Photo]:
        resp = self._t("photos").query(
            IndexName="event_id-index",
            KeyConditionExpression=Key("event_id").eq(event_id),
        )
        photos = [Photo.model_validate(i) for i in resp.get("Items", [])]
        if status is not None:
            photos = [p for p in photos if p.indexing_status == status]
        if search:
            q = search.lower()
            photos = [p for p in photos if q in p.original_filename.lower() or q in p.id.lower()]
        return photos[offset : offset + limit]

    def count_photos_by_status(self, event_id: str) -> dict[str, int]:
        photos = self.list_photos(event_id, limit=100000)
        counts = {s.value: 0 for s in IndexingStatus}
        for p in photos:
            counts[p.indexing_status.value] += 1
        counts["total"] = len(photos)
        return counts

    def update_photo_indexing(self, photo_id: str, **kwargs: Any) -> None:
        clean = {k: (v.value if hasattr(v, "value") else v) for k, v in kwargs.items() if v is not None}
        clean["updated_at"] = utc_now().isoformat()
        expr_parts = [f"#{k} = :{k}" for k in clean]
        self._t("photos").update_item(
            Key={"id": photo_id},
            UpdateExpression="SET " + ", ".join(expr_parts),
            ExpressionAttributeNames={f"#{k}": k for k in clean},
            ExpressionAttributeValues={f":{k}": _to_dynamo(v) for k, v in clean.items()},
        )

    def reset_failed_photos(self, event_id: str) -> int:
        failed = self.list_photos(event_id, status=IndexingStatus.FAILED, limit=100000)
        for p in failed:
            self.update_photo_indexing(p.id, status=IndexingStatus.PENDING, error_message="")
        return len(failed)

    def delete_photo(self, photo_id: str) -> bool:
        self._t("photos").delete_item(Key={"id": photo_id})
        return True

    def save_faces(self, faces: list[Face]) -> None:
        # Cloud serving relies on FAISS bundle's face_map; raw embeddings stay out of DynamoDB.
        return None

    def get_faces_for_photo(self, photo_id: str) -> list[Face]:
        return []

    def get_photo_id_by_embedding_ref(self, event_id: str, embedding_reference: int) -> Optional[str]:
        return None

    def get_max_embedding_ref(self, event_id: str) -> int:
        return 0

    def create_guest_session(self, session: GuestSession) -> GuestSession:
        item = _to_dynamo(session.model_dump(mode="json"))
        item["ttl_epoch"] = int(session.expires_at.timestamp())
        self._t("sessions").put_item(Item=item)
        return session

    def get_guest_session(self, session_id: str) -> Optional[GuestSession]:
        item = self._t("sessions").get_item(Key={"id": session_id}).get("Item")
        return GuestSession.model_validate(item) if item else None

    def create_or_get_search_job(self, job: SearchJob) -> tuple[SearchJob, bool]:
        resp = self._t("jobs").query(
            IndexName="session_idem-index",
            KeyConditionExpression=Key("session_id").eq(job.session_id)
            & Key("idempotency_key").eq(job.idempotency_key),
            Limit=1,
        )
        items = resp.get("Items", [])
        if items:
            return SearchJob.model_validate(items[0]), False
        self._t("jobs").put_item(Item=_to_dynamo(job.model_dump(mode="json")))
        return job, True

    def get_search_job(self, job_id: str) -> Optional[SearchJob]:
        item = self._t("jobs").get_item(Key={"id": job_id}).get("Item")
        return SearchJob.model_validate(item) if item else None

    def update_search_job(
        self,
        job_id: str,
        *,
        status: SearchJobStatus,
        match_count: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        updates: dict[str, Any] = {"status": status.value}
        if error_message is not None:
            updates["error_message"] = error_message
        if status == SearchJobStatus.PROCESSING:
            updates["started_at"] = utc_now().isoformat()
        elif status in (SearchJobStatus.COMPLETED, SearchJobStatus.FAILED):
            updates["completed_at"] = utc_now().isoformat()
        if match_count is not None:
            updates["match_count"] = match_count
        self._t("jobs").update_item(
            Key={"id": job_id},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in updates),
            ExpressionAttributeNames={f"#{k}": k for k in updates},
            ExpressionAttributeValues={f":{k}": _to_dynamo(v) for k, v in updates.items()},
        )

    def save_search_results(self, job_id: str, results: list[SearchResult]) -> None:
        with self._t("results").batch_writer() as batch:
            for r in results:
                batch.put_item(Item=_to_dynamo(r.model_dump(mode="json")))

    def get_search_results_with_photos(
        self, job_id: str, *, limit: int = 200, offset: int = 0
    ) -> list[tuple[SearchResult, Photo]]:
        resp = self._t("results").query(
            KeyConditionExpression=Key("search_job_id").eq(job_id)
        )
        results = sorted(
            [SearchResult.model_validate(i) for i in resp.get("Items", [])],
            key=lambda r: r.similarity_score,
            reverse=True,
        )[offset : offset + limit]
        out: list[tuple[SearchResult, Photo]] = []
        for r in results:
            photo = self.get_photo(r.photo_id)
            if photo:
                out.append((r, photo))
        return out

    def save_index_version(self, idx: IndexVersion) -> IndexVersion:
        self._t("index_versions").put_item(Item=_to_dynamo(idx.model_dump(mode="json")))
        return idx

    def list_index_versions(self, event_id: str) -> list[IndexVersion]:
        resp = self._t("index_versions").query(
            KeyConditionExpression=Key("event_id").eq(event_id)
        )
        items = [IndexVersion.model_validate(i) for i in resp.get("Items", [])]
        return sorted(items, key=lambda v: v.created_at, reverse=True)

    def activate_index_version(self, event_id: str, version: str) -> Optional[IndexVersion]:
        versions = self.list_index_versions(event_id)
        target = None
        for v in versions:
            new_status = (
                IndexVersionStatus.ACTIVE if v.version == version else IndexVersionStatus.ARCHIVED
            )
            self._t("index_versions").update_item(
                Key={"event_id": event_id, "version": v.version},
                UpdateExpression="SET #s = :s",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":s": new_status.value},
            )
            if v.version == version:
                target = v.model_copy(update={"status": IndexVersionStatus.ACTIVE})
        if target:
            self.update_event(event_id, index_version=version, status=EventStatus.READY)
        return target

    def create_download_job(self, job: DownloadJob) -> DownloadJob:
        self._t("downloads").put_item(Item=_to_dynamo(job.model_dump(mode="json")))
        return job

    def get_download_job(self, job_id: str) -> Optional[DownloadJob]:
        item = self._t("downloads").get_item(Key={"id": job_id}).get("Item")
        return DownloadJob.model_validate(item) if item else None

    def update_download_job(
        self,
        job_id: str,
        *,
        status: str,
        zip_object_key: Optional[str] = None,
        file_size: Optional[int] = None,
        expires_at: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        updates: dict[str, Any] = {"status": status}
        if zip_object_key is not None:
            updates["zip_object_key"] = zip_object_key
        if file_size is not None:
            updates["file_size"] = file_size
        if expires_at is not None:
            updates["expires_at"] = expires_at
        if error_message is not None:
            updates["error_message"] = error_message
        if status in (DownloadJobStatus.READY.value, DownloadJobStatus.FAILED.value):
            updates["completed_at"] = utc_now().isoformat()
        self._t("downloads").update_item(
            Key={"id": job_id},
            UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in updates),
            ExpressionAttributeNames={f"#{k}": k for k in updates},
            ExpressionAttributeValues={f":{k}": _to_dynamo(v) for k, v in updates.items()},
        )

    def record_download_event(
        self, session_id: str, event_id: str, photo_id: Optional[str], download_type: str
    ) -> None:
        self._t("audit").put_item(
            Item={
                "id": new_id("dl"),
                "actor_type": "guest",
                "actor_id": session_id,
                "event_id": event_id,
                "action": f"download:{download_type}",
                "details_json": json.dumps({"photo_id": photo_id}),
                "created_at": utc_now().isoformat(),
            }
        )

    def append_audit_log(self, entry: AuditLogEntry) -> None:
        self._t("audit").put_item(Item=_to_dynamo(entry.model_dump(mode="json")))

    def list_audit_logs(
        self, event_id: Optional[str] = None, limit: int = 50
    ) -> list[AuditLogEntry]:
        items = self._t("audit").scan(Limit=limit * 2).get("Items", [])
        logs = [AuditLogEntry.model_validate(i) for i in items]
        if event_id:
            logs = [l for l in logs if l.event_id == event_id]
        return sorted(logs, key=lambda l: l.created_at, reverse=True)[:limit]

    def get_admin_analytics(self, event_id: Optional[str] = None) -> dict[str, Any]:
        events = [self.get_event(event_id)] if event_id else self.list_events()
        events = [e for e in events if e is not None]
        return {
            "total_photos": sum(e.photo_count for e in events),
            "indexed_photos": sum(e.photo_count for e in events),
            "failed_photos": 0,
            "skipped_photos": 0,
            "storage_bytes": 0,
            "indexed_faces": sum(e.indexed_face_count for e in events),
            "guest_sessions": 0,
            "total_searches": 0,
            "successful_matches": 0,
            "no_match_searches": 0,
            "queue_backlog": 0,
            "avg_search_latency_ms": 0.0,
            "total_downloads": 0,
            "search_timeline": [],
        }
