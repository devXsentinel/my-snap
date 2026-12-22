# MY SNAP — System Architecture & Implementation Plan

## 1. High-Level Hybrid Architecture

EventSnap AI splits bulk compute (local Windows RTX GPU) from peak guest serving (stateless cloud API + autoscaling search workers + R2 CDN/signed URLs):

```
┌────────────────────────────────────────────────────────────────────────────┐
│ ADMIN WORKSTATION (Windows 11, i7-13650HX, 16GB RAM, RTX 4050 6GB)         │
│                                                                            │
│  [Google Drive API] / [Local Folder]                                       │
│          │ (Resumable batch download, SHA-256 + drive_file_id dedup)       │
│          ▼                                                                 │
│  [Local Indexer Engine] ──► Pillow/OpenCV Validation & WebP Thumbnails     │
│          │              ──► YuNet (MIT) + AuraFace-v1 (Apache-2.0) ONNX    │
│          │              ──► SQLite Master DB (Photos, Faces, Manifest)     │
│          │              ──► FAISS Index Builder + SHA-256 Bundle Export    │
│          ▼                                                                 │
│  [Cloud Sync CLI / UI] ───► Upload Originals + Thumbnails to Cloudflare R2 │
│                        ───► Upload Versioned FAISS Bundle (S3/R2)          │
│                        ───► Publish Event & IndexVersion to Cloud API/DB   │
└────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌────────────────────────────────────────────────────────────────────────────┐
│ CLOUD SERVING TIER (10,000 Guests / 1,000–2,000 Concurrent Searches)       │
│                                                                            │
│  [Next.js Frontend (Cloudflare Pages)]                                     │
│     ├── Public Landing & Guest Portal (Consent -> Selfie -> Results)       │
│     └── Protected Admin Console (Overview, Events, Indexer, Health)        │
│          │ HTTPS + Short-Lived Guest Session JWT / Admin RBAC JWT          │
│          ▼                                                                 │
│  [FastAPI Gateway (AWS ECS Fargate / Local Dev Server)]                    │
│     ├── Validates upload, enforces rate limits & consent                   │
│     ├── Temporary encrypted selfie staging (auto-TTL deleted)              │
│     ├── Enqueues SearchJob ──► [Amazon SQS / Local Async Queue + DLQ]      │
│     ├── Stores Sessions/Jobs/Results ──► [DynamoDB / SQLite Store]         │
│     └── Issues Short-Lived Signed R2 URLs & Async ZIP Download Jobs        │
│          │                                                                 │
│          ▼                                                                 │
│  [Search Worker Pool (ECS Fargate / Local Worker)]                         │
│     ├── Loads verified FAISS IndexVersion + matching ONNX model            │
│     ├── Detects single selfie face (rejects multi-face/blurry with prompt) │
│     ├── Computes normalized embedding -> FAISS search -> photo_id dedup    │
│     ├── Deletes temporary selfie immediately after embedding               │
│     └── Writes SearchResults & marks SearchJob completed (SSE / polling)   │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Repository Layout

```
eventsnap-ai/
├── docs/
│   ├── TECHNICAL_RESEARCH.md       # Repo & model licensing audit
│   ├── ARCHITECTURE_PLAN.md        # System design & schema
│   ├── WINDOWS_INSTALL.md          # Windows 11 local indexer setup
│   ├── LOCAL_INDEXING_GUIDE.md     # Step-by-step event indexing & calibration
│   ├── CLOUD_DEPLOYMENT.md         # AWS ECS, SQS, DynamoDB, R2, CF Pages
│   └── BENCHMARK_REPORT.md         # Generated & reproducible benchmark template
├── packages/
│   └── eventsnap_core/             # Shared Python core (recognition, FAISS, schemas, storage)
│       ├── config.py               # Pydantic settings (.env driven)
│       ├── logging_setup.py        # Structured JSON/console logging & audit logger
│       ├── recognition/
│       │   ├── base.py             # Abstract FaceRecognitionBackend, DetectedFace, Match
│       │   ├── alignment.py        # 5-point ArcFace affine warp + blur/quality checks
│       │   ├── yunet_detector.py   # OpenCV YuNet ONNX detector (MIT)
│       │   ├── aurafaces_embedder.py # fal/AuraFace-v1 ONNX embedder (Apache-2.0, 512-d)
│       │   ├── sface_embedder.py   # OpenCV SFace ONNX embedder (Apache-2.0, 128-d)
│       │   ├── factory.py          # Backend registry + model downloader/verifier
│       │   └── calibration.py      # FAR/FRR threshold calibration & evaluation
│       ├── index/
│       │   ├── faiss_store.py      # IndexFlatIP / IVFFlat / HNSW wrapper + IDMap2
│       │   └── bundle.py           # Versioned export, SHA-256 checksums, rollback
│       ├── db/
│       │   ├── models.py           # Pydantic & SQLAlchemy/SQLite domain models
│       │   ├── sqlite_repo.py      # Local master SQLite repository + migrations
│       │   ├── dynamodb_repo.py    # Cloud DynamoDB repository (single-table/multi-table)
│       │   └── store_factory.py    # Unified MetadataStore interface
│       └── storage/
│           ├── r2_client.py        # S3-compatible Cloudflare R2 + signed URLs
│           └── local_store.py      # Local object store adapter for zero-cloud dev/test
├── services/
│   ├── local_indexer/              # Windows 11 Bulk Indexing Service + Desktop GUI + CLI
│   │   ├── gdrive_source.py        # Google Drive OAuth2 + resumable batch downloader
│   │   ├── local_source.py         # Local folder scanner
│   │   ├── pipeline.py             # Bounded-concurrency batch indexer, pause/resume/retry
│   │   ├── thumbnails.py           # EXIF-aware orientation + WebP/JPEG thumbnails
│   │   ├── cloud_sync.py           # R2 photo/thumbnail/index sync + metadata publish
│   │   ├── cli.py                  # Typer CLI for headless/scripted indexing
│   │   └── desktop_app.py          # Windows 11 CustomTkinter native desktop GUI
│   ├── api/                        # FastAPI Cloud & Local Gateway
│   │   ├── main.py                 # App factory, CORS, health, lifespan
│   │   ├── auth.py                 # Admin RBAC JWT + short-lived Guest Session JWT
│   │   ├── rate_limit.py           # Sliding-window per-guest/IP rate limiter
│   │   ├── queue.py                # SQS + In-memory/SQLite local async queue + DLQ
│   │   ├── zip_worker.py           # Async expiring bulk ZIP archive generator
│   │   └── routers/
│   │       ├── guest.py            # Consent, selfie upload, job SSE/status, results, downloads
│   │       ├── admin.py            # Events, library, indexing triggers, analytics, health
│   │       └── public.py           # Public event info & privacy notice
│   └── search_worker/              # Stateless Search Worker (ECS Fargate / Local)
│       ├── worker.py               # SQS/Queue consumer, idempotency, retry, selfie cleanup
│       └── index_manager.py        # Versioned FAISS bundle loader, checksum verify, hot-reload
├── apps/
│   └── web/                        # Next.js (TypeScript) + Tailwind + Motion + Lucide
│       ├── src/app/                # Landing, Guest Portal (/events/[slug]), Admin (/admin)
│       ├── src/components/         # Editorial UI, SelfieCapture, MasonryGallery, AdminCharts
│       └── src/lib/                # Typed API client, SSE hook, auth storage
├── infra/
│   ├── docker/
│   │   ├── Dockerfile.api
│   │   ├── Dockerfile.worker
│   │   └── docker-compose.yml      # Local full-stack + LocalStack/MinIO emulation
│   └── aws/
│       └── terraform_blueprint.md  # ECS Fargate autoscaling, SQS+DLQ, DynamoDB, R2
├── scripts/
│   ├── download_models.py          # Fetches & verifies MIT/Apache-2.0 ONNX weights
│   ├── seed_demo_event.py          # Generates synthetic/sample test dataset for local E2E
│   └── benchmark.py                # Reproducible FAISS, indexing & concurrent API load test
├── tests/                          # Pytest unit, integration, auth, retry, and load tests
├── .env.example
└── pyproject.toml
```

---

## 3. Data Isolation, Privacy & Security Guarantees (India DPDP Act Ready)

1. **Explicit Consent Before Biometrics:** Guests must read the purpose limitation, retention window (default 24 hours for guest sessions, immediate deletion for selfies), and check explicit consent before `POST /api/v1/guest/sessions` creates a session.
2. **Immediate Selfie Deletion:** Uploaded selfies are encrypted/staged temporarily solely until the search worker computes the 512-d/128-d query vector, then immediately deleted (`os.unlink` / `delete_object`). Selfies are never persisted in SQLite/DynamoDB or exposed in admin analytics.
3. **Zero Biometric Leakage:** Raw 512-d/128-d embeddings and FAISS vectors never cross public/browser APIs. Only `photo_id`, thumbnail URL, dimensions, and optional confidence band are returned.
4. **Event Isolation:** Every FAISS index and query is strictly scoped to `event_id` (no cross-event identity tracking).
5. **Secure Downloads:** Original photos live in private R2 buckets (`originals/{event_id}/{photo_id}.{ext}`) and are delivered only via short-lived presigned URLs (default 120s TTL) after verifying the guest session owns a `SearchResult` containing that `photo_id`.

---

## 4. Staged Implementation Plan

- **Stage 1 (Done):** Open-source research, commercial model audit, architecture plan.
- **Stage 2:** Python workspace (`pyproject.toml`), `.env.example`, config, SQLite/DynamoDB models & migrations, storage abstraction.
- **Stage 3:** Pluggable `FaceRecognitionBackend` (YuNet + AuraFace-v1 + SFace fallback), quality/blur gating, FAISS store (`IndexFlatIP`, `IndexIVFFlat`, `IndexHNSWFlat`, `IndexIDMap2`), calibration module, versioned bundle exporter.
- **Stage 4:** Local Windows 11 Indexer (`gdrive_source`, `local_source`, bounded-concurrency resumable pipeline, thumbnails, cloud sync, CLI, and CustomTkinter desktop app).
- **Stage 5:** FastAPI Backend + Search Worker (SQS/local queue, DLQ, idempotency, rate limit, SSE progress, async ZIP builder, R2 presigned downloads, admin endpoints).
- **Stage 6:** Next.js TypeScript Frontend (Cinematic landing page, Guest selfie flow + masonry gallery + lightbox + bulk download, Admin analytics dashboard connected to live API).
- **Stage 7:** Automated `pytest` suite, FAISS & concurrency load benchmark (`100`, `500`, `1,000`, `2,000` virtual concurrent users), Docker configs, and installation/deployment guides.
