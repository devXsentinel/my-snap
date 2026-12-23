"""FastAPI application factory for MY SNAP."""

from __future__ import annotations

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from packages.mysnap_core.config import Settings, get_settings
from packages.mysnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.mysnap_core.logging_setup import configure_logging
from packages.mysnap_core.recognition.base import FaceRecognitionService
from packages.mysnap_core.recognition.factory import create_recognition_service
from packages.mysnap_core.storage.base import ObjectStore
from packages.mysnap_core.storage.r2_client import create_object_store
from services.api.queue import LocalSearchQueue
from services.api.rate_limit import SlidingWindowRateLimiter
from services.api.routers import admin, guest, public
from services.search_worker.worker import SearchWorker


def create_app(
    *,
    settings: Settings | None = None,
    metadata_store: SQLiteMetadataStore | None = None,
    object_store: ObjectStore | None = None,
    recognition: FaceRecognitionService | None = None,
    queue: LocalSearchQueue | None = None,
    start_embedded_worker: bool = True,
) -> FastAPI:
    configure_logging()
    cfg = settings or get_settings()
    cfg.ensure_directories()

    db = metadata_store or SQLiteMetadataStore(cfg.sqlite_path)
    storage = object_store or create_object_store(cfg)
    rec = recognition or create_recognition_service(cfg)
    q = queue if queue is not None else LocalSearchQueue()

    worker: SearchWorker | None = None
    if start_embedded_worker:
        worker = SearchWorker(
            settings=cfg,
            metadata_store=db,
            object_store=storage,
            queue=q,
            recognition=rec,
            concurrency=4,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        executor = worker.start_background() if worker else None
        try:
            yield
        finally:
            if worker:
                worker.stop()
            if executor:
                executor.shutdown(wait=False)

    app = FastAPI(
        title="MY SNAP API",
        version="0.1.0",
        description="Local-first hybrid event photography face discovery platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.settings = cfg
    app.state.db = db
    app.state.storage = storage
    app.state.recognition = rec
    app.state.queue = q
    app.state.worker = worker
    app.state.rate_limiter = SlidingWindowRateLimiter(
        max_requests=cfg.rate_limit_searches_per_min, window_seconds=60
    )
    app.state.pipelines = {}

    app.include_router(public.router)
    app.include_router(guest.router)
    app.include_router(admin.router)

    return app


def run() -> None:
    cfg = get_settings()
    uvicorn.run(
        "services.api.main:create_app",
        factory=True,
        host=cfg.api_host,
        port=cfg.api_port,
        reload=False,
    )


if __name__ == "__main__":
    run()
