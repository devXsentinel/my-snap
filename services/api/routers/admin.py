"""Protected administrator API endpoints (RBAC protected)."""

from __future__ import annotations

import json
import threading
from datetime import timedelta
from pathlib import Path
from typing import Any, Optional

import psutil
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel

from packages.mysnap_core.config import Settings
from packages.mysnap_core.db.models import (
    AuditLogEntry,
    Event,
    EventStatus,
    IndexingStatus,
    IndexVersion,
    Photo,
)
from packages.mysnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.mysnap_core.index.bundle import IndexBundleManager
from packages.mysnap_core.index.faiss_store import FaissVectorStore
from services.api.auth import (
    create_access_token,
    get_app_settings,
    get_db,
    require_admin,
    verify_admin_credentials,
)
from services.local_indexer.cloud_sync import CloudSyncService
from services.local_indexer.local_source import LocalFolderSource, SourcePhoto
from services.local_indexer.pipeline import LocalIndexingPipeline

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class AdminLoginRequest(BaseModel):
    username: str
    password: str


class CreateEventRequest(BaseModel):
    name: str
    slug: str
    event_date: str
    similarity_threshold: float = 0.42
    retention_hours: int = 720
    source_type: str = "local"
    source_ref: Optional[str] = None


class UpdateEventRequest(BaseModel):
    name: Optional[str] = None
    event_date: Optional[str] = None
    similarity_threshold: Optional[float] = None
    retention_hours: Optional[int] = None
    source_type: Optional[str] = None
    source_ref: Optional[str] = None
    status: Optional[EventStatus] = None


class StartIndexRequest(BaseModel):
    source_type: str = "local"  # "local" | "gdrive"
    source_ref: Optional[str] = None
    publish_bundle: bool = True


class SyncManifestRequest(BaseModel):
    event: dict[str, Any]
    photos: list[dict[str, Any]]
    index_versions: list[dict[str, Any]]
    active_version: Optional[str] = None


@router.post("/login")
def admin_login(
    body: AdminLoginRequest,
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    if not verify_admin_credentials(body.username, body.password, settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid administrator credentials",
        )
    token = create_access_token(
        subject=body.username,
        role="admin",
        secret=settings.jwt_secret,
        expires_delta=timedelta(hours=12),
    )
    db.append_audit_log(
        AuditLogEntry(
            actor_type="admin",
            actor_id=body.username,
            action="admin_login",
        )
    )
    return {"token": token, "username": body.username, "role": "admin"}


@router.get("/overview")
def admin_overview(
    request: Request,
    event_id: Optional[str] = None,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    events = db.list_events()
    selected_event = (
        db.get_event(event_id) if event_id else (events[0] if events else None)
    )
    analytics = db.get_admin_analytics(selected_event.id if selected_event else None)
    logs = db.list_audit_logs(selected_event.id if selected_event else None, limit=20)
    worker = getattr(request.app.state, "worker", None)
    queue = getattr(request.app.state, "queue", None)
    return {
        "active_event": selected_event.model_dump(mode="json") if selected_event else None,
        "events_count": len(events),
        "metrics": analytics,
        "system": {
            "api_status": "healthy",
            "worker": worker.health() if worker else {"status": "external"},
            "queue": queue.stats() if queue else {},
            "cpu_percent": psutil.cpu_percent(interval=None),
            "ram_percent": psutil.virtual_memory().percent,
        },
        "recent_activity": [l.model_dump(mode="json") for l in logs],
    }


@router.get("/events")
def admin_list_events(
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> list[dict[str, Any]]:
    return [e.model_dump(mode="json") for e in db.list_events()]


@router.post("/events", status_code=status.HTTP_201_CREATED)
def admin_create_event(
    body: CreateEventRequest,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    if db.get_event_by_slug(body.slug):
        raise HTTPException(status_code=409, detail="Event slug already exists")
    evt = db.create_event(
        Event(
            name=body.name,
            slug=body.slug,
            event_date=body.event_date,
            similarity_threshold=body.similarity_threshold,
            retention_hours=body.retention_hours,
            source_type=body.source_type,
            source_ref=body.source_ref,
        )
    )
    db.append_audit_log(
        AuditLogEntry(
            actor_type="admin",
            actor_id=admin["sub"],
            event_id=evt.id,
            action="event_created",
            details_json=json.dumps({"slug": evt.slug}),
        )
    )
    return evt.model_dump(mode="json")


@router.patch("/events/{event_id}")
def admin_update_event(
    event_id: str,
    body: UpdateEventRequest,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    updated = db.update_event(
        event_id,
        name=body.name,
        event_date=body.event_date,
        similarity_threshold=body.similarity_threshold,
        retention_hours=body.retention_hours,
        source_type=body.source_type,
        source_ref=body.source_ref,
        status=body.status,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Event not found")
    return updated.model_dump(mode="json")


@router.delete("/events/{event_id}")
def admin_delete_event(
    event_id: str,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, bool]:
    ok = db.delete_event(event_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Event not found")
    return {"deleted": True}


@router.get("/events/{event_id}/photos")
def admin_list_photos(
    event_id: str,
    request: Request,
    status_filter: Optional[IndexingStatus] = None,
    search: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    photos = db.list_photos(
        event_id, status=status_filter, search=search, limit=min(200, limit), offset=offset
    )
    counts = db.count_photos_by_status(event_id)
    storage = request.app.state.storage
    items = []
    for p in photos:
        d = p.model_dump(mode="json")
        d["thumbnail_url"] = (
            storage.generate_signed_url(p.thumbnail_key, expires_in_seconds=3600)
            if p.thumbnail_key
            else None
        )
        items.append(d)
    return {"counts": counts, "items": items}


@router.get("/events/{event_id}/photos/{photo_id}/original-url")
def admin_photo_original_url(
    event_id: str,
    photo_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, str]:
    photo = db.get_photo(photo_id)
    if not photo or photo.event_id != event_id:
        raise HTTPException(status_code=404, detail="Photo not found")
    storage = request.app.state.storage
    key = photo.r2_object_key
    if not key or not storage.exists(key):
        if photo.local_path and Path(photo.local_path).is_file():
            key = f"originals/{event_id}/{photo.id}{Path(photo.local_path).suffix.lower() or '.jpg'}"
            storage.put_file(key, Path(photo.local_path), content_type="image/jpeg")
        else:
            raise HTTPException(status_code=404, detail="Original photo unavailable")
    url = storage.generate_signed_url(
        key,
        expires_in_seconds=settings.signed_url_ttl_seconds,
        download_filename=photo.original_filename,
    )
    return {"download_url": url}


@router.delete("/events/{event_id}/photos/{photo_id}")
def admin_delete_photo(
    event_id: str,
    photo_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    photo = db.get_photo(photo_id)
    if not photo or photo.event_id != event_id:
        raise HTTPException(status_code=404, detail="Photo not found")

    # Remove from working FAISS index if present
    work_dir = settings.index_dir / event_id / "working"
    removed_vecs = 0
    if (work_dir / "faces.faiss").is_file():
        vstore = FaissVectorStore.load(work_dir)
        removed_vecs = vstore.remove_photo(photo_id)
        vstore.save(work_dir)

    storage = request.app.state.storage
    if photo.thumbnail_key:
        storage.delete(photo.thumbnail_key)
    if photo.r2_object_key:
        storage.delete(photo.r2_object_key)
    db.delete_photo(photo_id)
    return {"deleted": True, "removed_embeddings": removed_vecs}


# --- Indexing orchestration from Admin UI ---
@router.post("/events/{event_id}/index/start")
def admin_start_indexing(
    event_id: str,
    body: StartIndexRequest,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    event = db.get_event(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    folder = body.source_ref or event.source_ref
    if body.source_type == "local":
        if not folder or not Path(folder).is_dir():
            raise HTTPException(status_code=400, detail=f"Valid local folder required (got: {folder})")
        src = LocalFolderSource(folder)
        total = src.count_photos()
        sources_iter = src.iter_photos()
    else:
        raise HTTPException(status_code=400, detail="Use local CLI/Desktop App for interactive Google Drive OAuth")

    db.update_event(event_id, source_type=body.source_type, source_ref=folder)
    pipelines: dict[str, LocalIndexingPipeline] = request.app.state.pipelines
    pipeline = LocalIndexingPipeline(
        settings=settings,
        metadata_store=db,  # type: ignore[arg-type]
        object_store=request.app.state.storage,
        recognition=request.app.state.recognition,
    )
    pipelines[event_id] = pipeline

    def _run():
        pipeline.run(
            event_id=event_id,
            sources=sources_iter,
            total_hint=total,
            publish_bundle=body.publish_bundle,
        )

    threading.Thread(target=_run, daemon=True, name=f"indexer-{event_id}").start()
    return {"status": "started", "event_id": event_id, "total_discovered": total}


@router.post("/events/{event_id}/index/pause")
def admin_pause_indexing(
    event_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, str]:
    p = request.app.state.pipelines.get(event_id)
    if not p:
        raise HTTPException(status_code=404, detail="No active indexing run")
    p.pause()
    return {"status": "pausing"}


@router.post("/events/{event_id}/index/resume")
def admin_resume_indexing(
    event_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, str]:
    p = request.app.state.pipelines.get(event_id)
    if not p:
        raise HTTPException(status_code=404, detail="No active indexing run")
    p.resume()
    return {"status": "resumed"}


@router.post("/events/{event_id}/index/cancel")
def admin_cancel_indexing(
    event_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
) -> dict[str, str]:
    p = request.app.state.pipelines.get(event_id)
    if not p:
        raise HTTPException(status_code=404, detail="No active indexing run")
    p.cancel()
    return {"status": "cancelling"}


@router.post("/events/{event_id}/index/retry-failed")
def admin_retry_failed(
    event_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    failed = db.list_photos(event_id, status=IndexingStatus.FAILED, limit=50_000)
    reset_count = db.reset_failed_photos(event_id)
    sources = [
        SourcePhoto(
            filename=p.original_filename,
            local_path=Path(p.local_path),
            file_size=p.file_size,
            drive_file_id=p.drive_file_id,
        )
        for p in failed
        if p.local_path and Path(p.local_path).is_file()
    ]
    if sources:
        pipeline = LocalIndexingPipeline(
            settings=settings,
            metadata_store=db,  # type: ignore[arg-type]
            object_store=request.app.state.storage,
            recognition=request.app.state.recognition,
        )
        request.app.state.pipelines[event_id] = pipeline
        threading.Thread(
            target=lambda: pipeline.run(event_id=event_id, sources=sources, total_hint=len(sources)),
            daemon=True,
        ).start()
    return {"reset_count": reset_count, "queued_retry": len(sources)}


@router.get("/events/{event_id}/index/progress")
def admin_index_progress(
    event_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    p: Optional[LocalIndexingPipeline] = request.app.state.pipelines.get(event_id)
    if p and p.latest_progress:
        snap = p.latest_progress
        return {
            "event_id": snap.event_id,
            "run_id": snap.run_id,
            "status": snap.status,
            "total_discovered": snap.total_discovered,
            "processed_images": snap.processed_images,
            "remaining_images": snap.remaining_images,
            "detected_faces": snap.detected_faces,
            "skipped_images": snap.skipped_images,
            "failed_images": snap.failed_images,
            "current_batch": snap.current_batch,
            "images_per_sec": snap.images_per_sec,
            "eta_seconds": snap.eta_seconds,
            "cpu_percent": snap.cpu_percent,
            "ram_used_mb": snap.ram_used_mb,
            "gpu_util_percent": snap.gpu_util_percent,
            "gpu_mem_used_mb": snap.gpu_mem_used_mb,
            "model_version": snap.model_version,
            "index_version": snap.index_version,
        }
    latest_run = getattr(db, "get_latest_indexing_run", lambda _eid: None)(event_id)
    counts = db.count_photos_by_status(event_id)
    event = db.get_event(event_id)
    return {
        "event_id": event_id,
        "status": latest_run["status"] if latest_run else (event.status.value if event else "idle"),
        "total_discovered": latest_run["total_discovered"] if latest_run else counts["total"],
        "processed_images": latest_run["processed_count"] if latest_run else counts["indexed"],
        "remaining_images": max(0, counts["pending"]),
        "detected_faces": event.indexed_face_count if event else 0,
        "skipped_images": counts["skipped"],
        "failed_images": counts["failed"],
        "current_batch": latest_run["current_batch"] if latest_run else 0,
        "images_per_sec": latest_run["images_per_sec"] if latest_run else 0.0,
        "eta_seconds": None,
        "cpu_percent": psutil.cpu_percent(interval=None),
        "ram_used_mb": round(psutil.Process().memory_info().rss / (1024 * 1024), 1),
        "gpu_util_percent": None,
        "gpu_mem_used_mb": None,
        "model_version": request.app.state.recognition.model_version,
        "index_version": event.index_version if event else None,
    }


@router.post("/events/{event_id}/sync-cloud")
def admin_sync_cloud(
    event_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    sync = CloudSyncService(
        settings=settings,
        metadata_store=db,
        object_store=request.app.state.storage,
    )
    res = sync.sync_event(
        event_id,
        model_version=request.app.state.recognition.model_version,
    )
    worker = getattr(request.app.state, "worker", None)
    if worker:
        worker.index_manager.invalidate(event_id)
    return {
        "event_id": res.event_id,
        "uploaded_originals": res.uploaded_originals,
        "skipped_existing": res.skipped_existing,
        "failed_uploads": res.failed_uploads,
        "index_version": res.index_version,
        "checksum": res.checksum,
    }


@router.post("/events/{event_id}/sync-manifest")
def admin_receive_manifest(
    event_id: str,
    body: SyncManifestRequest,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    """Receive synced event/photo/index version manifest from a remote local workstation."""
    evt = Event.model_validate(body.event)
    if db.get_event(evt.id):
        db.update_event(
            evt.id,
            name=evt.name,
            status=evt.status,
            photo_count=evt.photo_count,
            indexed_face_count=evt.indexed_face_count,
            index_version=evt.index_version,
        )
    else:
        db.create_event(evt)

    for p_raw in body.photos:
        db.upsert_photo(Photo.model_validate(p_raw))
    for v_raw in body.index_versions:
        db.save_index_version(IndexVersion.model_validate(v_raw))
    if body.active_version:
        db.activate_index_version(event_id, body.active_version)
        worker = getattr(request.app.state, "worker", None)
        if worker:
            worker.index_manager.invalidate(event_id)
    return {"synced": True, "photos": len(body.photos)}


@router.get("/events/{event_id}/index-versions")
def admin_index_versions(
    event_id: str,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> list[dict[str, Any]]:
    return [v.model_dump(mode="json") for v in db.list_index_versions(event_id)]


@router.post("/events/{event_id}/index-versions/{version}/activate")
def admin_activate_index_version(
    event_id: str,
    version: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    activated = db.activate_index_version(event_id, version)
    if not activated:
        raise HTTPException(status_code=404, detail="Index version not found")
    worker = getattr(request.app.state, "worker", None)
    if worker:
        worker.index_manager.invalidate(event_id)
    return activated.model_dump(mode="json")


@router.post("/events/{event_id}/index/rebuild")
def admin_rebuild_index(
    event_id: str,
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    recognition = request.app.state.recognition
    vstore = FaissVectorStore(dim=recognition.embedding_dim, index_type="flat")
    faces_count = recognition.rebuild_index(event_id, db, vstore)
    work_dir = settings.index_dir / event_id / "working"
    vstore.save(work_dir)
    bundle_mgr = IndexBundleManager(
        local_index_dir=settings.index_dir,
        object_store=request.app.state.storage,
        metadata_store=db,
    )
    ver = bundle_mgr.export_and_publish(
        event_id=event_id,
        vector_store=vstore,
        model_version=recognition.model_version,
        activate=True,
    )
    worker = getattr(request.app.state, "worker", None)
    if worker:
        worker.index_manager.invalidate(event_id)
    return {"rebuilt_faces": faces_count, "index_version": ver.version}


@router.get("/analytics")
def admin_analytics(
    event_id: Optional[str] = None,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    return db.get_admin_analytics(event_id)


@router.get("/audit-logs")
def admin_audit_logs(
    event_id: Optional[str] = None,
    limit: int = 50,
    admin: dict[str, Any] = Depends(require_admin),
    db: SQLiteMetadataStore = Depends(get_db),
) -> list[dict[str, Any]]:
    return [l.model_dump(mode="json") for l in db.list_audit_logs(event_id, limit=limit)]


@router.get("/health")
def admin_system_health(
    request: Request,
    admin: dict[str, Any] = Depends(require_admin),
    settings: Settings = Depends(get_app_settings),
    db: SQLiteMetadataStore = Depends(get_db),
) -> dict[str, Any]:
    worker = getattr(request.app.state, "worker", None)
    queue = getattr(request.app.state, "queue", None)
    events = db.list_events()
    return {
        "api": {"status": "healthy", "env": settings.env},
        "database": {"backend": "sqlite", "status": "healthy", "events": len(events)},
        "storage": {"backend": settings.storage_backend, "status": "available"},
        "queue": queue.stats() if queue else {},
        "worker": worker.health() if worker else {"status": "external"},
        "recognition_model": request.app.state.recognition.model_version,
        "execution_provider": request.app.state.recognition.embedder.execution_provider,
        "system": {
            "cpu_percent": psutil.cpu_percent(interval=None),
            "ram_percent": psutil.virtual_memory().percent,
            "disk_free_gb": round(psutil.disk_usage(str(settings.data_dir)).free / (1024**3), 2),
        },
    }
