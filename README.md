<div align="center">

# MY SNAP

### *Every Moment. Found.*

**A local-first, production-oriented AI event photography discovery platform.**  
Built for large-scale events (~50,000 original photographs, ~10,000 guests, 1,000–2,000 concurrent guest searches) with commercially permitted face recognition models, privacy-first selfie handling, and a refined editorial web experience.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=next.js&logoColor=white)](https://nextjs.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Async_API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![FAISS](https://img.shields.io/badge/FAISS-Vector_Search-0467DF)](https://github.com/facebookresearch/faiss)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-indigo.svg)](pyproject.toml)

</div>

---

## Why MY SNAP?

At major weddings, summits, festivals, and galas, photographers capture tens of thousands of candid frames—yet guests rarely find all the photos they appear in. **MY SNAP** solves this without burning cloud GPU budgets or sacrificing guest privacy:

1. **Local-First Bulk Indexing**: Heavy face detection, alignment, embedding extraction, thumbnail generation, and FAISS index building run on the photographer's Windows 11 workstation (CLI or native Desktop GUI) using local folders or Google Drive OAuth2 in resumable batches.
2. **Low-Cost Cloud Serving**: Only versioned, SHA-256-verified FAISS bundles, optimized WebP thumbnails, and private originals sync to Cloudflare R2 + AWS ECS Fargate / SQS / DynamoDB to absorb peak guest traffic.
3. **Privacy & India DPDP Act Compliance**: Guests grant explicit consent before biometric matching, selfies are purged immediately after vector extraction, embeddings are never exposed to browsers, and every index is strictly isolated per event.
4. **Commercially Permissive AI Stack**: Every default detector and recognizer weight was audited for commercial licensing—rejecting non-commercial research-only InsightFace packs (`buffalo_l`, `antelopev2`) in favor of **YuNet (`MIT`) + AuraFace-v1 (`Apache-2.0`) / SFace (`Apache-2.0`)**.

---

## System Architecture

```mermaid
flowchart LR
    subgraph Local["Windows 11 Studio Workstation (Bulk Compute)"]
        SRC["Google Drive OAuth / Local Folder"] -->|"Resumable batches + SHA-256 dedup"| IDX["Local Indexer (CLI & Desktop GUI)"]
        IDX -->|"Exif-aware WebP"| THUMB["Thumbnails"]
        IDX -->|"YuNet + AuraFace-v1 / SFace"| VEC["FAISS Index + SQLite Master DB"]
        VEC -->|"SHA-256 Verified Tarball"| SYNC["Cloud Sync Service"]
    end

    subgraph Cloud["Cloud Serving Tier (Peak Guest Traffic)"]
        WEB["Next.js 15 App (Landing / Guest / Admin)"] -->|"HTTPS + Short-Lived JWT"| API["FastAPI Gateway"]
        API -->|"Temp Selfie + SearchJob"| SQS["Amazon SQS / Local Queue + DLQ"]
        SQS --> WRK["Stateless Search Workers"]
        WRK -->|"Verified FAISS Bundle"| WRK
        WRK -->|"Purge Selfie Immediately"| STORE["Cloudflare R2 / Private Object Store"]
        WRK -->|"Save Photo IDs"| DB["DynamoDB / SQLite Store"]
        API -->|"120s Signed URLs & Async ZIPs"| STORE
    end

    SYNC --> STORE
    SYNC --> DB
```

---

## Core Features

### Guest Experience (`/find` & `/events/[slug]`)
- **Explicit Privacy Gate**: Clear purpose limitation, 24-hour session expiration, and immediate selfie deletion notice prior to biometric processing.
- **Smart Selfie Capture & Validation**: Mobile camera capture, drag-and-drop upload, blur/size rejection, and interactive **multi-face bounding-box selection** when multiple people appear in a selfie.
- **Real-Time Async Search**: Idempotent search submission (`X-Idempotency-Key`), SSE/polling status updates, and responsive masonry results gallery.
- **Secure Original Downloads**: Fullscreen keyboard-navigable lightbox (`Esc`, `←`, `→`), single original downloads via short-lived signed URLs, and asynchronous expiring ZIP archives for selected or all matched originals.

### Local Windows Indexer (`services/local_indexer`)
- **Dual Import Sources**: Resumable Google Drive OAuth2 folder streaming (`gdrive_source.py`) and recursive local directory scanning (`local_source.py`).
- **Crash-Safe & Bounded Memory**: Never loads 50,000 originals into RAM; streams configurable batches with `pause`, `resume`, `cancel`, and `retry-failed`.
- **Native Desktop App & CLI**: Full CustomTkinter dark GUI (`launch-gui`) and Typer CLI (`create-event`, `index-local`, `index-gdrive`, `retry-failed`, `calibrate`, `sync-cloud`).

### Administrator Studio (`/admin`)
- Protected RBAC JWT console connected to live backend endpoints:
  - **Overview & Analytics**: Real photo/face counts, search timelines, storage usage, and audit feed.
  - **Event & Library Management**: Create/edit events, filter photos by indexing status, delete photos (automatically removing FAISS vectors), and sync to cloud.
  - **Live Indexing Controls & Index Versioning**: Start/pause/resume/cancel indexing, view CPU/RAM/GPU telemetry, rebuild indexes, and roll back between verified FAISS versions.
  - **Settings**: Tune per-event cosine similarity thresholds and retention windows.

---

## Commercially Audited AI & Vector Stack

| Component | Model / Technology | License | Role |
|---|---|---|---|
| **Face Detector** | OpenCV Zoo `face_detection_yunet_2023mar.onnx` | **MIT** | Bounding box + 5 facial landmarks |
| **Alignment & Quality** | 5-point `112×112` ArcFace affine warp + Laplacian blur gate | **Apache-2.0** | Identical indexing & query preprocessing |
| **Primary Embedder** | `fal/AuraFace-v1` (`glintr100.onnx`, 512-d) | **Apache-2.0** | High-accuracy commercial face embeddings |
| **Lightweight Embedder** | OpenCV Zoo `face_recognition_sface_2021dec.onnx` (128-d) | **Apache-2.0** | Fast CPU fallback & offline testing |
| **Vector Search** | FAISS (`IndexFlatIP`, `IndexIVFFlat`, `IndexHNSWFlat`) | **MIT** | Sub-10ms L2-normalized cosine similarity |

> Full open-source architecture research (CompreFace, Immich, LibrePhotos) and licensing provenance are documented in [docs/TECHNICAL_RESEARCH.md](docs/TECHNICAL_RESEARCH.md).

---

## Measured Benchmarks

Measured locally on a Windows 11 workstation (see [docs/BENCHMARK_REPORT.md](docs/BENCHMARK_REPORT.md) and [scripts/benchmark.py](scripts/benchmark.py)):

| FAISS Index (125,000 × 512-d vectors) | Build Time | p50 Latency | p95 Latency |
|---|---:|---:|---:|
| `IndexFlatIP` (Exact Cosine) | 64.7 ms | 8.458 ms | 9.868 ms |
| `IndexIVFFlat` (`nlist=256`, `nprobe=16`) | 336.0 ms | 1.130 ms | 1.454 ms |
| `IndexHNSWFlat` (`M=32`, `efSearch=64`, 50k slice) | 5,562.9 ms | 0.803 ms | 1.029 ms |

In-process ASGI + SQLite WAL load testing across **100, 500, 1,000, and 2,000** virtual concurrent search submissions completed with **0 errors** across all 3,600 requests (for horizontal production scaling, switch `EVENTSNAP_METADATA_BACKEND=dynamodb`, `EVENTSNAP_QUEUE_BACKEND=sqs`, and `EVENTSNAP_STORAGE_BACKEND=r2`).

---

## Quick Start (Local Development)

### 1. Backend & AI Models (Python 3.12+)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env

# Download commercially permitted ONNX weights (YuNet, SFace, AuraFace-v1)
.\.venv\Scripts\python.exe scripts/download_models.py

# Seed a ready-to-search demo event from bundled sample photos
.\.venv\Scripts\python.exe scripts/seed_demo_event.py

# Start FastAPI backend + embedded search worker
.\.venv\Scripts\python.exe -m uvicorn services.api.main:create_app --factory --port 8000
```

### 2. Frontend (Next.js 15 + TypeScript)
```powershell
cd apps/web
npm install
npm run dev
```
Open:
- **Landing Page**: `http://localhost:3000`
- **Guest Portal**: `http://localhost:3000/find` (or `http://localhost:3000/events/demo-gala-2026`)
- **Admin Studio**: `http://localhost:3000/admin` (credentials from `EVENTSNAP_ADMIN_USERNAME` / `EVENTSNAP_ADMIN_PASSWORD` in `.env`)

### 3. Local Windows Desktop Indexer & CLI
```powershell
# Launch native CustomTkinter Windows GUI
.\.venv\Scripts\python.exe -m services.local_indexer.cli launch-gui

# Or run CLI commands
.\.venv\Scripts\python.exe -m services.local_indexer.cli --help
.\.venv\Scripts\python.exe -m services.local_indexer.cli calibrate --samples-dir ".\calibration_samples"
```

### 4. Run Automated Tests & Benchmarks
```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe scripts/benchmark.py
```

---

## Repository Layout

```text
my-snap/
├── apps/web/                     # Next.js 15 TypeScript + Tailwind + Motion frontend
├── packages/eventsnap_core/      # Shared recognition, FAISS bundles, DB repos, R2/local storage
├── services/
│   ├── local_indexer/            # Windows 11 batch indexer, Drive OAuth, cloud sync, CLI & GUI
│   ├── api/                      # FastAPI gateway, auth/RBAC, rate limiter, SSE, async ZIPs
│   └── search_worker/            # Stateless SQS/local search worker & index hot-reloader
├── infra/
│   ├── docker/                   # Dockerfiles & docker-compose.yml
│   └── aws/                      # ECS Fargate, SQS+DLQ, DynamoDB & R2 terraform blueprint
├── scripts/                      # Model downloader, demo seeder, reproducible benchmarks
├── tests/                        # Unit, integration, security, RBAC & DLQ pytest suite
└── docs/                         # Research, architecture, Windows/Cloud guides & benchmarks
```

---

## Documentation

- [Technical Research & Model Licensing](docs/TECHNICAL_RESEARCH.md)
- [System Architecture Plan](docs/ARCHITECTURE_PLAN.md)
- [Windows 11 Installation Guide](docs/WINDOWS_INSTALL.md)
- [Local Indexing & Calibration Guide](docs/LOCAL_INDEXING_GUIDE.md)
- [Cloud Deployment Guide (AWS + Cloudflare)](docs/CLOUD_DEPLOYMENT.md)
- [Benchmark Report](docs/BENCHMARK_REPORT.md)
- [AWS Infrastructure Blueprint](infra/aws/terraform_blueprint.md)
