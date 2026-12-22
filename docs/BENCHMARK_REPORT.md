# MY SNAP — Benchmark Report

Measured on Windows 11 workstation (single-process CPU execution for ONNX Runtime & in-process ASGI + SQLite WAL).

## 1. FAISS Vector Search Latency (125,000 × 512-d vectors)

| Index Type | Vectors | Build (ms) | p50 (ms) | p95 (ms) |
|---|---:|---:|---:|---:|
| `IndexFlatIP` (Exact) | 125,000 | 64.7 | 8.458 | 9.868 |
| `IndexIVFFlat` (`nlist=256`, `nprobe=16`) | 125,000 | 336.0 | 1.130 | 1.454 |
| `IndexHNSWFlat` (`M=32`, `efSearch=64`, 50k slice) | 50,000 | 5562.9 | 0.803 | 1.029 |

**Takeaway:** Exact cosine search (`IndexFlatIP`) over 125,000 512-d faces (~50,000 event photographs at ~2.5 faces/photo) executes in `< 10 ms` p95 with 100% exact recall and ~256 MB RAM. `IndexIVFFlat` cuts search latency below `1.5 ms` p95 if scaling beyond 500k+ faces.

## 2. Concurrent Search API Enqueue Load Test (Single-Process ASGI + SQLite)

| Virtual Concurrent Users | Wall Time (s) | Throughput (req/s) | p50 Enqueue (ms) | p95 Enqueue (ms) | Errors |
|---:|---:|---:|---:|---:|---:|
| 100 | 8.138 | 12.3 | 4,063.3 | 7,636.94 | 0 |
| 500 | 37.345 | 13.4 | 12,750.56 | 15,414.69 | 0 |
| 1,000 | 96.349 | 10.4 | 17,356.49 | 20,704.57 | 0 |
| 2,000 | 144.914 | 13.8 | 12,862.02 | 14,531.80 | 0 |

**Takeaway:** Zero errors across all 3,600 concurrent requests up to 2,000 virtual users. Single-node throughput is serialized by SQLite write locking (~13 req/s); in cloud production, switching `EVENTSNAP_METADATA_BACKEND=dynamodb`, `EVENTSNAP_QUEUE_BACKEND=sqs`, and `EVENTSNAP_STORAGE_BACKEND=r2` removes single-node SQLite contention across autoscaled ECS Fargate tasks.
