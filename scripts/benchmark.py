"""Reproducible FAISS, indexing throughput, and concurrent API load benchmark."""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

import faiss
import httpx
import numpy as np
import psutil

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.eventsnap_core.config import Settings
from packages.eventsnap_core.db.models import Event
from packages.eventsnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.eventsnap_core.recognition.alignment import l2_normalize
from packages.eventsnap_core.recognition.factory import create_recognition_service
from packages.eventsnap_core.storage.local_store import LocalObjectStore
from services.api.main import create_app
from services.local_indexer.local_source import LocalFolderSource
from services.local_indexer.pipeline import LocalIndexingPipeline


def benchmark_faiss(num_vectors: int = 125_000, dim: int = 512, queries: int = 200) -> list[dict]:
    rng = np.random.default_rng(1234)
    data = l2_normalize(rng.normal(size=(num_vectors, dim)).astype(np.float32))
    q_vecs = l2_normalize(rng.normal(size=(queries, dim)).astype(np.float32))

    results = []
    # 1. Exact FlatIP
    t0 = time.perf_counter()
    flat = faiss.IndexFlatIP(dim)
    flat.add(data)
    build_ms = (time.perf_counter() - t0) * 1000.0
    latencies = []
    for q in q_vecs:
        s = time.perf_counter()
        flat.search(q.reshape(1, dim), 500)
        latencies.append((time.perf_counter() - s) * 1000.0)
    latencies.sort()
    results.append({
        "index": "IndexFlatIP (Exact)",
        "vectors": num_vectors,
        "dim": dim,
        "build_ms": round(build_ms, 1),
        "p50_ms": round(statistics.median(latencies), 3),
        "p95_ms": round(latencies[int(0.95 * len(latencies))], 3),
    })

    # 2. IVFFlat
    t0 = time.perf_counter()
    quant = faiss.IndexFlatIP(dim)
    ivf = faiss.IndexIVFFlat(quant, dim, 256, faiss.METRIC_INNER_PRODUCT)
    ivf.train(data[:20_000])
    ivf.add(data)
    ivf.nprobe = 16
    build_ms = (time.perf_counter() - t0) * 1000.0
    latencies = []
    for q in q_vecs:
        s = time.perf_counter()
        ivf.search(q.reshape(1, dim), 500)
        latencies.append((time.perf_counter() - s) * 1000.0)
    latencies.sort()
    results.append({
        "index": "IndexIVFFlat (nlist=256, nprobe=16)",
        "vectors": num_vectors,
        "dim": dim,
        "build_ms": round(build_ms, 1),
        "p50_ms": round(statistics.median(latencies), 3),
        "p95_ms": round(latencies[int(0.95 * len(latencies))], 3),
    })

    # 3. HNSWFlat
    t0 = time.perf_counter()
    hnsw = faiss.IndexHNSWFlat(dim, 32, faiss.METRIC_INNER_PRODUCT)
    hnsw.hnsw.efConstruction = 64
    hnsw.hnsw.efSearch = 64
    hnsw.add(data[:50_000])  # representative 50k slice for fast build
    build_ms = (time.perf_counter() - t0) * 1000.0
    latencies = []
    for q in q_vecs:
        s = time.perf_counter()
        hnsw.search(q.reshape(1, dim), 500)
        latencies.append((time.perf_counter() - s) * 1000.0)
    latencies.sort()
    results.append({
        "index": "IndexHNSWFlat (M=32, efSearch=64, 50k slice)",
        "vectors": 50_000,
        "dim": dim,
        "build_ms": round(build_ms, 1),
        "p50_ms": round(statistics.median(latencies), 3),
        "p95_ms": round(latencies[int(0.95 * len(latencies))], 3),
    })
    return results


async def run_load_level(app, session_token: str, selfie_bytes: bytes, concurrency: int) -> dict:
    transport = httpx.ASGITransport(app=app)
    latencies: list[float] = []
    errors = 0

    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        sem = asyncio.Semaphore(min(concurrency, 200))

        async def one_guest(i: int):
            nonlocal errors
            async with sem:
                t0 = time.perf_counter()
                try:
                    resp = await client.post(
                        "/api/v1/guest/search",
                        headers={
                            "Authorization": f"Bearer {session_token}",
                            "X-Idempotency-Key": f"load-{concurrency}-{i}",
                        },
                        files={"file": (f"selfie_{i}.jpg", selfie_bytes, "image/jpeg")},
                    )
                    if resp.status_code not in (200, 202):
                        errors += 1
                except Exception:
                    errors += 1
                latencies.append((time.perf_counter() - t0) * 1000.0)

        t_start = time.perf_counter()
        await asyncio.gather(*(one_guest(i) for i in range(concurrency)))
        total_s = time.perf_counter() - t_start

    latencies.sort()
    return {
        "virtual_concurrent_users": concurrency,
        "total_wall_s": round(total_s, 3),
        "req_per_sec": round(concurrency / max(0.001, total_s), 1),
        "p50_enqueue_ms": round(statistics.median(latencies), 2),
        "p95_enqueue_ms": round(latencies[int(0.95 * len(latencies))], 2),
        "errors": errors,
    }


def main() -> None:
    print("Running FAISS benchmarks (125,000 x 512-d vectors)...")
    faiss_res = benchmark_faiss()
    for row in faiss_res:
        print(" ", row)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp_path = Path(tmp)
        photos_dir = tmp_path / "photos"
        photos_dir.mkdir()
        for idx, name in enumerate(
            ["hero-gala.jpg", "showcase-couple.jpg", "showcase-keynote.jpg", "showcase-selfie.jpg"]
        ):
            src = Path("apps/web/public/images") / name
            if src.is_file():
                (photos_dir / f"{idx}_{name}").write_bytes(src.read_bytes())

        cfg = Settings(
            data_dir=tmp_path / "data",
            sqlite_path=tmp_path / "data" / "bench.db",
            models_dir=Path("./data/models").resolve(),
            index_dir=tmp_path / "data" / "indexes",
            temp_dir=tmp_path / "data" / "tmp",
            local_objects_dir=tmp_path / "data" / "objects",
            recognition_backend="yunet_sface",
            use_gpu=False,
        )
        cfg.ensure_directories()
        db = SQLiteMetadataStore(cfg.sqlite_path)
        storage = LocalObjectStore(cfg.local_objects_dir, cfg.jwt_secret)
        rec = create_recognition_service(cfg, auto_download=False)
        evt = db.create_event(Event(name="Bench Gala", slug="bench-gala", event_date="2026-12-23"))

        pipeline = LocalIndexingPipeline(
            settings=cfg, metadata_store=db, object_store=storage, recognition=rec
        )
        idx_prog = pipeline.run(
            event_id=evt.id,
            sources=LocalFolderSource(photos_dir).iter_photos(),
            total_hint=4,
        )

        app = create_app(
            settings=cfg,
            metadata_store=db,
            object_store=storage,
            recognition=rec,
            start_embedded_worker=True,
        )
        app.state.rate_limiter.max_requests = 100_000
        from fastapi.testclient import TestClient

        load_results = []
        selfie_bytes = Path("apps/web/public/images/showcase-selfie.jpg").read_bytes()
        with TestClient(app) as client:
            ses = client.post(
                "/api/v1/guest/sessions",
                json={"event_slug": "bench-gala", "consent_accepted": True},
            ).json()
            token = ses["token"]

            async def run_all():
                for n in (100, 500, 1000, 2000):
                    r = await run_load_level(app, token, selfie_bytes, n)
                    print("Load:", r)
                    load_results.append(r)

            asyncio.run(run_all())

    report_md = [
        "# EventSnap AI — Benchmark Report",
        "",
        f"- **Model:** `{rec.model_version}` (`{rec.embedder.execution_provider}`)",
        f"- **Host RAM:** {round(psutil.virtual_memory().total / (1024**3), 1)} GB | CPU cores: {psutil.cpu_count()}",
        f"- **Local Indexing Sample:** {idx_prog.processed_images} images, {idx_prog.detected_faces} faces, `{idx_prog.images_per_sec} img/s`",
        "",
        "## 1. FAISS Vector Search Latency (125,000 × 512-d vectors)",
        "",
        "| Index Type | Vectors | Build (ms) | p50 (ms) | p95 (ms) |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in faiss_res:
        report_md.append(
            f"| {r['index']} | {r['vectors']:,} | {r['build_ms']} | {r['p50_ms']} | {r['p95_ms']} |"
        )
    report_md += [
        "",
        "## 2. Concurrent Search API Enqueue Load Test (In-Process ASGI)",
        "",
        "| Virtual Users | Wall Time (s) | Throughput (req/s) | p50 (ms) | p95 (ms) | Errors |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for l in load_results:
        report_md.append(
            f"| {l['virtual_concurrent_users']} | {l['total_wall_s']} | {l['req_per_sec']} | "
            f"{l['p50_enqueue_ms']} | {l['p95_enqueue_ms']} | {l['errors']} |"
        )
    report_md += [
        "",
        "> Note: API enqueue tests measure FastAPI validation + staging + queue submission on a single local process. "
        "Production ECS Fargate deployments scale horizontally behind ALB + Amazon SQS.",
    ]
    Path("docs/BENCHMARK_REPORT.md").write_text("\n".join(report_md), encoding="utf-8")
    print("Wrote docs/BENCHMARK_REPORT.md")


if __name__ == "__main__":
    main()
