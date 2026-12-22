# MY SNAP — Technical Research & Licensing Analysis

**Document Status:** Approved Baseline (Stage 1)  
**Target Scale:** ~50,000 original event photographs, ~10,000 guests, 1,000–2,000 concurrent guest searches at peak.

---

## 1. Open-Source Reference Architecture Analysis

Before designing EventSnap AI, three open-source media and face-recognition platforms were studied to extract proven architectural patterns while strictly respecting software and model licenses.

### 1.1 Exadel CompreFace (`exadel-inc/CompreFace`)

- **Repository License:** Apache License 2.0 (permissive for commercial use, modification, and proprietary distribution with attribution).
- **Architecture Inspected:**
  - Microservice split: `compreface-fe` (Nginx reverse proxy + admin SPA), `compreface-admin` (RBAC, collections, API keys), `compreface-api` (REST gateway authenticated via `x-api-key`), PostgreSQL, and `compreface-embedding-calculator` (Python ML worker).
  - **ML Pipeline (`embedding-calculator/src/services/facescan/`):** Modular `plugins/` architecture (`facenet`, `insightface`) plus shared `mixins.py` implementing a clean 4-stage pipeline:
    1. **Detection:** Locate bounding boxes + 5-point facial landmarks, filter by `det_prob_threshold`.
    2. **Alignment:** Affine warp of the face crop to canonical template coordinates so tilt/scale variations do not corrupt embeddings.
    3. **Embedding Calculation:** Extract fixed-length normalized vector embeddings.
    4. **Matching:** Compare normalized vectors via cosine similarity / Euclidean distance against stored subject embeddings.
- **Patterns Adopted in EventSnap AI:**
  - Strict separation between the public/API tier and the ML inference worker.
  - Pluggable `FaceRecognitionBackend` abstraction (detector + aligner + embedder) so models can be swapped without rewriting indexing or search logic.
  - Identical preprocessing and alignment at both indexing time and guest-query time.
  - Configurable detection confidence, minimum face size, blur rejection, and similarity thresholds.
- **Patterns Excluded:**
  - CompreFace stores embeddings in PostgreSQL and performs linear/DB scans per collection, and ships a heavy Java/Spring + multi-DB Docker stack. EventSnap replaces this with a local-first SQLite + FAISS pipeline for 50k photos and a lean FastAPI + FAISS + SQS + DynamoDB cloud search tier.

### 1.2 Immich (`immich-app/immich`)

- **Repository License:** **AGPL-3.0**. Because AGPL-3.0 is strong copyleft for networked services, **zero source code is copied from Immich**; only high-level architectural concepts are studied and independently implemented.
- **Architecture Inspected:**
  - Server (NestJS) + PostgreSQL (VectorChord/pgvector) + Valkey/Redis (BullMQ async queues) + decoupled Python FastAPI `immich-machine-learning` service.
  - **Ingestion & Deduplication:** Computes cryptographic file hashes (SHA-1/SHA-256) and tracks source device/asset IDs (`localIdentifier`) to prevent duplicate ingestion and redundant ML work.
  - **Thumbnail & Preview Hierarchy:** Generates web-optimized thumbnails/previews (`sharp` / `libvips`) so galleries load rapidly and ML runs on bounded-resolution decoded images rather than 40 MB RAW files, while keeping originals untouched.
  - **Hardware Acceleration:** Supports CUDA/ONNX Runtime execution providers in the ML worker.
- **Patterns Adopted in EventSnap AI:**
  - Dual-key deduplication (`drive_file_id` + `sha256` content hash).
  - Generating optimized WebP/JPEG thumbnails for fast masonry gallery delivery and keeping originals private in object storage.
  - Bounded-memory batch streaming during bulk ingestion (never loading 50k images into RAM).
  - Asynchronous job queuing (SQS in cloud, resumable manifest queue locally).

### 1.3 LibrePhotos (`LibrePhotos/librephotos`)

- **Repository License:** MIT License.
- **Architecture Inspected:**
  - Django + DRF (`uvicorn`) API, database-backed job queue (`apps/backend/api/jobs`), background worker supervisor (`manage.py run_workers`), and internal HTTP ML sidecar services (`start_service` with health supervision and idle memory reclamation).
  - **ML Migration Lesson:** LibrePhotos migrated away from `dlib` (`face_recognition`) to **ONNX Runtime** pipelines for drastically faster throughput, cleaner packaging without C++ compiler toolchains, better pose/lighting robustness, and lower memory overhead.
- **Patterns Adopted in EventSnap AI:**
  - Pure **ONNX Runtime** inference (`onnxruntime-gpu` locally on Windows RTX 4050, `onnxruntime` CPU/GPU in cloud containers) — avoids shipping multi-gigabyte PyTorch dependencies in lean cloud search workers.
  - Persistent SQLite job/manifest state for crash-safe pause, resume, and retry-failed workflows.
  - Explicit worker health monitoring and telemetry (throughput, queue depth, RAM/GPU usage).

---

## 2. Pretrained Model Licensing & Provenance Audit

> **Policy:** An open-source Python wrapper (MIT/Apache) does **not** grant commercial rights to pretrained model weights. Every detector and recognizer was audited independently.

| Component / Model | Wrapper License | Weights License | Training Data / Provenance Notes | Commercial Status | Decision |
|---|---|---|---|---|---|
| **InsightFace (`buffalo_l`, `buffalo_s`, `antelopev2`)** | MIT (`insightface` pkg) | **Non-Commercial Research Only** | WebFace / MS1MV2 / Glint360K | **RESTRICTED** (requires paid InsightFace commercial license) | **REJECTED** as default; supported only as optional bring-your-own-license adapter |
| **dlib ResNet (`dlib_face_recognition_resnet_model_v1`)** | Boost Software License | Author-declared Public Domain | ~3M faces incl. VGGFace & FaceScrub (academic/non-commercial clauses) | **GRAY AREA** + slower CPU HOG/CNN & C++ build issues | **REJECTED** |
| **OpenCV Zoo YuNet (`face_detection_yunet_2023mar.onnx`)** | Apache-2.0 (OpenCV) | **MIT License** (`opencv/opencv_zoo`) | WIDER FACE benchmark dataset | **PERMISSIVE (Commercial OK)**; note WIDER FACE academic origin for compliance audit | **ADOPTED** (Primary Face Detector + 5-Point Landmarks) |
| **`fal/AuraFace-v1` (`glintr100.onnx`)** | Apache-2.0 / ONNX | **Apache-2.0 License** | Curated publicly & commercially available face datasets | **PERMISSIVE (Commercial OK)**; ResNet100 ArcFace 512-d | **ADOPTED** (Primary High-Accuracy Recognizer) |
| **OpenCV Zoo SFace (`face_recognition_sface_2021dec.onnx`)** | Apache-2.0 (OpenCV) | **Apache-2.0 License** (`opencv/opencv_zoo`) | MS-Celeb-1M derivatives noted in original paper | **PERMISSIVE Code & Weights** (Apache-2.0); 128-d lightweight model | **ADOPTED** (Lightweight CPU/Offline Fallback & Test Backend) |

### 2.1 Trade-offs & Mitigation

1. **Accuracy vs. Licensing (`AuraFace-v1` vs. InsightFace `buffalo_l`):**
   - `fal/AuraFace-v1` (`glintr100.onnx`) uses the same ResNet100 architecture and `112x112` RGB `[-1, 1]` 5-point ArcFace alignment as InsightFace, making it a clean commercial-safe drop-in.
   - Community evaluations note slightly lower separation on certain demographic edge cases compared to non-commercial InsightFace weights, meaning cosine similarity thresholds should be calibrated (typically `0.38–0.48` vs `0.35–0.42`).
   - **Mitigation:** EventSnap includes a built-in **Threshold Calibration CLI & Evaluation Report** (`calibrate_thresholds.py`) that measures False Acceptance Rate (FAR / false positives) and False Rejection Rate (FRR / false negatives) on representative labelled event samples before going live, plus a completely swappable `FaceRecognitionBackend` interface.
2. **YuNet + 5-Point Alignment:**
   - YuNet directly predicts `(x, y, w, h)`, confidence score, and **5 facial landmarks** (right eye, left eye, nose tip, right mouth corner, left mouth corner) in a single forward pass (~2–8 ms).
   - Feeding those exact 5 landmarks into `cv2.estimateAffinePartial2D` against standard `ARCFACE_DST` `(112, 112)` coordinates produces canonical aligned crops for both `AuraFace-v1` and `SFace`.
3. **Quality Gating (Rejecting Unusable Faces):**
   - Before embedding, every detected face passes quality gates:
     - Detection score `>= min_detection_confidence` (default `0.75` indexing, `0.80` selfie).
     - Face box dimensions `>= min_face_size_px` (default `40px` indexing, `80px` selfie).
     - Sharpness via Variance of Laplacian (`>= min_blur_variance`, rejecting motion-blurred/out-of-focus faces).
     - Landmark geometry sanity (inter-ocular distance & yaw/roll ratio bounds).

---

## 3. Vector Search (FAISS) Decisions

- **Baseline Index (`IndexFlatIP` + ID mapping):**
  - Embeddings are strictly L2-normalized (`||v||_2 = 1`), so Inner Product (`IndexFlatIP`) equals exact Cosine Similarity.
  - Memory footprint for 50,000 photos × 2.5 faces/photo = 125,000 embeddings:
    - 512-d (`AuraFace-v1`, float32): `125,000 * 512 * 4 bytes = 256 MB` RAM.
    - 128-d (`SFace`, float32): `125,000 * 128 * 4 bytes = 64 MB` RAM.
  - Query latency for exact `IndexFlatIP` on 125k vectors is ~1–4 ms on CPU — fast enough that **exact search** gives 100% recall with zero approximation loss at 50k–250k face scale.
- **Approximate Scaling Path (`IndexIVFFlat` / `IndexHNSWFlat`):**
  - Our FAISS wrapper (`FaissVectorStore`) benchmarks `IndexFlatIP`, `IndexIVFFlat`, and `IndexHNSWFlat` and supports `IndexIDMap2` for `remove_photo(photo_id)` and incremental updates without full rebuilds when removing single photos.
- **Versioned Artifact Packaging:**
  - Local indexer exports an immutable, checksummed bundle (`manifest.json`, `faces.faiss`, `face_map.sqlite` / `face_map.parquet` or `face_map.json`, `model_meta.json`, SHA-256 checksums) so cloud workers verify model compatibility (`model_id`, `embedding_dim`, `preprocessing_version`) before hot-swapping an index version.
