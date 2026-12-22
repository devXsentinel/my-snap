"""Guest selfie validation, asynchronous face search, SSE updates, and secure downloads."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import timedelta
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from packages.eventsnap_core.config import Settings
from packages.eventsnap_core.db.base import MetadataStore
from packages.eventsnap_core.db.models import (
    AuditLogEntry,
    DownloadJob,
    DownloadJobStatus,
    GuestSession,
    SearchJob,
    SearchJobStatus,
    new_id,
    utc_now,
)
from packages.eventsnap_core.recognition.base import FaceRecognitionService
from services.api.auth import create_access_token, get_app_settings, get_db, require_guest_session
from services.api.queue import SearchQueueMessage

router = APIRouter(prefix="/api/v1/guest", tags=["guest"])

MAX_SELFIE_BYTES = 10 * 1024 * 1024  # 10 MB


class CreateSessionRequest(BaseModel):
    event_slug: str
    consent_accepted: bool


class ZipDownloadRequest(BaseModel):
    search_job_id: Optional[str] = None
    photo_ids: Optional[list[str]] = None
    download_all: bool = False


def _confidence_band(score: float) -> str:
    if score >= 0.62:
        return "Very High"
    if score >= 0.50:
        return "High"
    return "Good"


@router.post("/sessions")
def create_guest_session(
    body: CreateSessionRequest,
    request: Request,
    settings: Settings = Depends(get_app_settings),
    db: MetadataStore = Depends(get_db),
) -> dict[str, Any]:
    if not body.consent_accepted:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit biometric processing consent is required.",
        )
    event = db.get_event_by_slug(body.event_slug) or db.get_event(body.event_slug)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    if not event.index_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This event gallery is still being indexed. Please check back shortly.",
        )

    client_ip = request.client.host if request.client else "unknown"
    ip_hash = hashlib.sha256(f"{settings.jwt_secret}:{client_ip}".encode("utf-8")).hexdigest()[:24]
    now = utc_now()
    expires = now + timedelta(hours=settings.guest_session_ttl_hours)

    session = db.create_guest_session(
        GuestSession(
            event_id=event.id,
            consent_timestamp=now,
            consent_ip_hash=ip_hash,
            expires_at=expires,
        )
    )
    db.append_audit_log(
        AuditLogEntry(
            actor_type="guest",
            actor_id=session.id,
            event_id=event.id,
            action="consent_granted",
            details_json=json.dumps({"ip_hash": ip_hash}),
        )
    )
    token = create_access_token(
        subject=session.id,
        role="guest",
        secret=settings.jwt_secret,
        expires_delta=timedelta(hours=settings.guest_session_ttl_hours),
        extra={"event_id": event.id},
    )
    return {
        "session_id": session.id,
        "event_id": event.id,
        "event_name": event.name,
        "token": token,
        "expires_at": expires.isoformat(),
    }


@router.post("/selfie/validate")
async def validate_selfie(
    request: Request,
    file: UploadFile = File(...),
    session: GuestSession = Depends(require_guest_session),
) -> dict[str, Any]:
    raw = await file.read()
    if not raw or len(raw) > MAX_SELFIE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selfie must be a non-empty image under 10 MB.",
        )
    arr = np.frombuffer(raw, dtype=np.uint8)
    img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported or corrupted image format. Please upload JPEG, PNG, or WebP.",
        )

    recognition: FaceRecognitionService = request.app.state.recognition
    faces = recognition.detect_faces(img_bgr, is_selfie=True, only_usable=False)
    h_img, w_img = img_bgr.shape[:2]

    usable = []
    rejected = []
    usable_idx = 0
    for f in faces:
        box = {"x": f.bbox[0], "y": f.bbox[1], "width": f.bbox[2], "height": f.bbox[3]}
        if f.is_usable:
            usable.append(
                {
                    "index": usable_idx,
                    "bbox": box,
                    "confidence": round(f.confidence, 3),
                    "blur_score": round(f.blur_score, 1),
                }
            )
            usable_idx += 1
        else:
            rejected.append({"bbox": box, "reason": f.rejection_reason})

    if len(usable) == 0:
        validation_status = "invalid"
        message = (
            "No clear face detected. Ensure good lighting, remove sunglasses/masks, "
            "and center your face in the frame."
        )
    elif len(usable) > 1:
        validation_status = "select_face"
        message = f"Detected {len(usable)} faces. Tap your face to continue, or upload a solo selfie."
    else:
        validation_status = "ready"
        message = "Clear face detected. Ready to search!"

    return {
        "status": validation_status,
        "message": message,
        "image_width": w_img,
        "image_height": h_img,
        "usable_faces": usable,
        "rejected_faces": rejected,
    }


@router.post("/search", status_code=status.HTTP_202_ACCEPTED)
async def submit_search(
    request: Request,
    file: UploadFile = File(...),
    selected_face_index: Optional[int] = Form(default=None),
    x_idempotency_key: Optional[str] = Header(default=None),
    session: GuestSession = Depends(require_guest_session),
    settings: Settings = Depends(get_app_settings),
    db: MetadataStore = Depends(get_db),
) -> dict[str, Any]:
    request.app.state.rate_limiter.check(f"guest:{session.id}")

    raw = await file.read()
    if not raw or len(raw) > MAX_SELFIE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selfie must be a non-empty image under 10 MB.",
        )

    idem_key = x_idempotency_key or hashlib.sha256(
        raw + f":{selected_face_index}".encode("utf-8")
    ).hexdigest()

    event = db.get_event(session.event_id)
    if not event or not event.index_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Event index is not currently available.",
        )

    job_candidate = SearchJob(
        session_id=session.id,
        event_id=session.event_id,
        idempotency_key=idem_key,
    )
    job, created = db.create_or_get_search_job(job_candidate)
    if not created:
        return {
            "job_id": job.id,
            "status": job.status.value,
            "deduplicated": True,
        }

    # Quick pre-check decode so bad uploads fail fast before hitting SQS
    arr = np.frombuffer(raw, dtype=np.uint8)
    img_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img_bgr is None:
        db.update_search_job(
            job.id, status=SearchJobStatus.FAILED, error_message="Unsupported image file"
        )
        raise HTTPException(status_code=400, detail="Unsupported or corrupted image file.")

    selfie_key = f"tmp_selfies/{session.id}/{job.id}.jpg"
    request.app.state.storage.put_bytes(selfie_key, raw, content_type="image/jpeg")

    request.app.state.queue.enqueue(
        SearchQueueMessage(
            job_id=job.id,
            session_id=session.id,
            event_id=session.event_id,
            selfie_object_key=selfie_key,
            similarity_threshold=event.similarity_threshold,
            selected_face_index=selected_face_index,
        )
    )
    db.append_audit_log(
        AuditLogEntry(
            actor_type="guest",
            actor_id=session.id,
            event_id=session.event_id,
            action="search_submitted",
            details_json=json.dumps({"job_id": job.id}),
        )
    )
    return {
        "job_id": job.id,
        "status": job.status.value,
        "deduplicated": False,
    }


@router.get("/search/{job_id}")
def get_search_status(
    job_id: str,
    session: GuestSession = Depends(require_guest_session),
    db: MetadataStore = Depends(get_db),
) -> dict[str, Any]:
    job = db.get_search_job(job_id)
    if not job or job.session_id != session.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search job not found")
    return {
        "job_id": job.id,
        "status": job.status.value,
        "match_count": job.match_count,
        "error_message": job.error_message,
        "submitted_at": job.submitted_at.isoformat(),
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


@router.get("/search/{job_id}/events")
async def stream_search_status(
    job_id: str,
    session: GuestSession = Depends(require_guest_session),
    db: MetadataStore = Depends(get_db),
) -> StreamingResponse:
    job = db.get_search_job(job_id)
    if not job or job.session_id != session.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search job not found")

    async def event_stream():
        last_status = None
        for _ in range(120):
            current = db.get_search_job(job_id)
            if not current:
                break
            payload = {
                "job_id": current.id,
                "status": current.status.value,
                "match_count": current.match_count,
                "error_message": current.error_message,
            }
            if current.status != last_status:
                last_status = current.status
                yield f"data: {json.dumps(payload)}\n\n"
            if current.status in (SearchJobStatus.COMPLETED, SearchJobStatus.FAILED):
                break
            await asyncio.sleep(0.25)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/search/{job_id}/results")
def get_search_results(
    job_id: str,
    request: Request,
    limit: int = 100,
    offset: int = 0,
    session: GuestSession = Depends(require_guest_session),
    settings: Settings = Depends(get_app_settings),
    db: MetadataStore = Depends(get_db),
) -> dict[str, Any]:
    job = db.get_search_job(job_id)
    if not job or job.session_id != session.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search job not found")

    rows = db.get_search_results_with_photos(job_id, limit=min(250, limit), offset=offset)
    storage = request.app.state.storage
    items = []
    for res, photo in rows:
        thumb_url = None
        if photo.thumbnail_key:
            thumb_url = storage.generate_signed_url(
                photo.thumbnail_key,
                expires_in_seconds=3600,
            )
        items.append(
            {
                "photo_id": photo.id,
                "filename": photo.original_filename,
                "width": photo.width,
                "height": photo.height,
                "file_size": photo.file_size,
                "thumbnail_url": thumb_url,
                "similarity_score": round(res.similarity_score, 4),
                "confidence_band": _confidence_band(res.similarity_score),
            }
        )
    return {
        "job_id": job.id,
        "status": job.status.value,
        "total": job.match_count,
        "items": items,
    }


@router.post("/downloads/photo/{photo_id}")
def authorize_single_download(
    photo_id: str,
    request: Request,
    session: GuestSession = Depends(require_guest_session),
    settings: Settings = Depends(get_app_settings),
    db: MetadataStore = Depends(get_db),
) -> dict[str, Any]:
    if not db.session_owns_photo(session.id, photo_id):  # type: ignore[attr-defined]
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to download this photograph.",
        )
    photo = db.get_photo(photo_id)
    if not photo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")

    storage = request.app.state.storage
    key = photo.r2_object_key
    if not key or not storage.exists(key):
        # Auto-stage from local_path if running locally without separate sync
        if photo.local_path and Path(photo.local_path).is_file():
            ext = Path(photo.local_path).suffix.lower() or ".jpg"
            key = f"originals/{photo.event_id}/{photo.id}{ext}"
            storage.put_file(key, Path(photo.local_path), content_type="image/jpeg")
        else:
            raise HTTPException(status_code=404, detail="Original image object is unavailable.")

    signed_url = storage.generate_signed_url(
        key,
        expires_in_seconds=settings.signed_url_ttl_seconds,
        download_filename=photo.original_filename,
    )
    db.record_download_event(session.id, session.event_id, photo.id, "single")
    return {
        "photo_id": photo.id,
        "filename": photo.original_filename,
        "download_url": signed_url,
        "expires_in_seconds": settings.signed_url_ttl_seconds,
    }


@router.post("/downloads/zip", status_code=status.HTTP_202_ACCEPTED)
def start_zip_download(
    body: ZipDownloadRequest,
    request: Request,
    session: GuestSession = Depends(require_guest_session),
    db: MetadataStore = Depends(get_db),
) -> dict[str, Any]:
    photo_ids: list[str] = []
    if body.download_all and body.search_job_id:
        job = db.get_search_job(body.search_job_id)
        if not job or job.session_id != session.id:
            raise HTTPException(status_code=404, detail="Search job not found")
        rows = db.get_search_results_with_photos(job.id, limit=2000, offset=0)
        photo_ids = [p.id for _, p in rows]
    elif body.photo_ids:
        for pid in body.photo_ids:
            if not db.session_owns_photo(session.id, pid):  # type: ignore[attr-defined]
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Unauthorized photo ID in selection: {pid}",
                )
            photo_ids.append(pid)

    if not photo_ids:
        raise HTTPException(status_code=400, detail="No authorized photos selected for ZIP.")

    dl_job = request.app.state.zip_manager.submit_zip_job(
        DownloadJob(
            session_id=session.id,
            event_id=session.event_id,
            photo_ids=photo_ids,
        )
    )
    return {
        "download_job_id": dl_job.id,
        "status": dl_job.status.value,
        "total_files": len(photo_ids),
    }


@router.get("/downloads/zip/{download_job_id}")
def get_zip_status(
    download_job_id: str,
    request: Request,
    session: GuestSession = Depends(require_guest_session),
    settings: Settings = Depends(get_app_settings),
    db: MetadataStore = Depends(get_db),
) -> dict[str, Any]:
    dl_job = db.get_download_job(download_job_id)
    if not dl_job or dl_job.session_id != session.id:
        raise HTTPException(status_code=404, detail="Download job not found")

    done_count, total_count = request.app.state.zip_manager.get_progress(download_job_id)
    download_url = None
    if dl_job.status == DownloadJobStatus.READY and dl_job.zip_object_key:
        if dl_job.expires_at and dl_job.expires_at < utc_now():
            db.update_download_job(dl_job.id, status=DownloadJobStatus.EXPIRED.value)
            dl_job.status = DownloadJobStatus.EXPIRED
        else:
            download_url = request.app.state.storage.generate_signed_url(
                dl_job.zip_object_key,
                expires_in_seconds=settings.signed_url_ttl_seconds,
                download_filename=f"MYSNAP_{dl_job.event_id}.zip",
            )

    return {
        "download_job_id": dl_job.id,
        "status": dl_job.status.value,
        "processed_files": done_count,
        "total_files": total_count or len(dl_job.photo_ids),
        "file_size": dl_job.file_size,
        "download_url": download_url,
        "expires_at": dl_job.expires_at.isoformat() if dl_job.expires_at else None,
        "error_message": dl_job.error_message,
    }
