"""Public endpoints (health, event discovery, consent notice, signed local storage delivery)."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from packages.mysnap_core.config import Settings
from packages.mysnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.mysnap_core.storage.local_store import LocalObjectStore
from services.api.auth import get_app_settings, get_db

router = APIRouter(prefix="/api/v1", tags=["public"])

INDIA_DPDP_PRIVACY_NOTICE = (
    "By proceeding, you consent to MY SNAP processing your uploaded selfie solely to "
    "extract a temporary mathematical facial descriptor and match you with photographs from "
    "this specific event. Your selfie is automatically and permanently deleted immediately "
    "after matching (typically within seconds). Facial descriptors are isolated to this "
    "event only, never shared across events, and your guest access session expires automatically "
    "after 24 hours in accordance with India's Digital Personal Data Protection (DPDP) Act."
)


@router.get("/health")
def public_health(request: Request) -> dict[str, Any]:
    worker = getattr(request.app.state, "worker", None)
    queue = getattr(request.app.state, "queue", None)
    return {
        "status": "ok",
        "service": "mysnap-api",
        "queue": queue.stats() if queue else {},
        "worker": worker.health() if worker else {"status": "external"},
    }


@router.get("/events")
def list_public_events(db: SQLiteMetadataStore = Depends(get_db)) -> list[dict[str, Any]]:
    events = db.list_events()
    return [
        {
            "id": e.id,
            "name": e.name,
            "slug": e.slug,
            "event_date": e.event_date,
            "status": e.status.value,
            "photo_count": e.photo_count,
            "index_ready": bool(e.index_version),
        }
        for e in events
    ]


@router.get("/events/{slug}")
def get_public_event(slug: str, db: SQLiteMetadataStore = Depends(get_db)) -> dict[str, Any]:
    event = db.get_event_by_slug(slug) or db.get_event(slug)
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return {
        "id": event.id,
        "name": event.name,
        "slug": event.slug,
        "event_date": event.event_date,
        "status": event.status.value,
        "photo_count": event.photo_count,
        "index_ready": bool(event.index_version),
        "privacy_notice": INDIA_DPDP_PRIVACY_NOTICE,
        "retention_hours": event.retention_hours,
    }


@router.get("/storage/object")
def serve_signed_local_object(
    request: Request,
    token: str = Query(...),
    sig: str = Query(...),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    """Verify HMAC signature and serve local stored thumbnails or signed original downloads."""
    storage = request.app.state.storage
    if not isinstance(storage, LocalObjectStore):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local signed storage endpoint disabled when R2 is active",
        )
    try:
        key, download_name = storage.verify_signed_token(token, sig)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc

    if not storage.exists(key):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Object not found")

    data = storage.get_bytes(key)
    ctype, _ = mimetypes.guess_type(key)
    headers: dict[str, str] = {}
    if download_name:
        safe_name = Path(download_name).name.replace('"', "")
        headers["Content-Disposition"] = f'attachment; filename="{safe_name}"'
        headers["Cache-Control"] = "private, no-store"
    elif key.startswith("thumbnails/"):
        headers["Cache-Control"] = "public, max-age=86400"
    return Response(content=data, media_type=ctype or "application/octet-stream", headers=headers)
