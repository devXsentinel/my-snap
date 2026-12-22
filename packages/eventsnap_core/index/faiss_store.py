"""FAISS vector store wrapper supporting FlatIP, IVFFlat, HNSW, and photo deletion."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Literal

import faiss
import numpy as np

from packages.eventsnap_core.recognition.alignment import l2_normalize

IndexType = Literal["flat", "ivf", "hnsw"]


class FaissVectorStore:
    """Thread-safe FAISS vector index mapped to stable photo IDs."""

    def __init__(self, dim: int = 512, index_type: IndexType = "flat") -> None:
        self.dim = dim
        self.index_type: IndexType = index_type
        self._lock = threading.RLock()
        self._id_to_photo: dict[int, str] = {}
        self._photo_to_ids: dict[str, list[int]] = {}
        self._index = self._build_empty_index(dim, index_type)

    @staticmethod
    def _build_empty_index(dim: int, index_type: IndexType) -> faiss.Index:
        if index_type == "flat":
            base = faiss.IndexFlatIP(dim)
            return faiss.IndexIDMap2(base)
        if index_type == "hnsw":
            # HNSW does not natively support remove_ids without IDMap reconstruction;
            # keep IndexHNSWFlat wrapped or fallback cleanly on delete.
            hnsw = faiss.IndexHNSWFlat(dim, 32, faiss.METRIC_INNER_PRODUCT)
            hnsw.hnsw.efConstruction = 128
            hnsw.hnsw.efSearch = 64
            return faiss.IndexIDMap2(hnsw)
        if index_type == "ivf":
            quantizer = faiss.IndexFlatIP(dim)
            nlist = 256
            ivf = faiss.IndexIVFFlat(quantizer, dim, nlist, faiss.METRIC_INNER_PRODUCT)
            ivf.nprobe = 16
            return ivf
        raise ValueError(f"Unsupported FAISS index_type: {index_type}")

    @property
    def ntotal(self) -> int:
        with self._lock:
            return int(self._index.ntotal)

    def reset(self) -> None:
        with self._lock:
            self._id_to_photo.clear()
            self._photo_to_ids.clear()
            self._index = self._build_empty_index(self.dim, self.index_type)

    def add_vectors(
        self,
        ref_ids: list[int],
        embeddings: np.ndarray,
        photo_ids: list[str],
    ) -> None:
        if not ref_ids:
            return
        vecs = np.ascontiguousarray(l2_normalize(embeddings), dtype=np.float32)
        if vecs.shape != (len(ref_ids), self.dim):
            raise ValueError(
                f"Expected shape ({len(ref_ids)}, {self.dim}), got {vecs.shape}"
            )
        ids_arr = np.asarray(ref_ids, dtype=np.int64)

        with self._lock:
            if self.index_type == "ivf" and not self._index.is_trained:
                if len(vecs) >= 256:
                    self._index.train(vecs)
                else:
                    # Fallback to flat until enough vectors exist to train IVF centroids
                    self.index_type = "flat"
                    self._index = self._build_empty_index(self.dim, "flat")

            self._index.add_with_ids(vecs, ids_arr)
            for rid, pid in zip(ref_ids, photo_ids):
                rid_int = int(rid)
                self._id_to_photo[rid_int] = pid
                self._photo_to_ids.setdefault(pid, []).append(rid_int)

    def search(self, query_embedding: np.ndarray, *, top_k: int = 500) -> list[tuple[int, str, float]]:
        q = np.ascontiguousarray(l2_normalize(query_embedding).reshape(1, self.dim), dtype=np.float32)
        with self._lock:
            if self._index.ntotal == 0:
                return []
            k = min(top_k, int(self._index.ntotal))
            scores, ids = self._index.search(q, k)
            results: list[tuple[int, str, float]] = []
            for rid, score in zip(ids[0], scores[0]):
                if int(rid) < 0:
                    continue
                photo_id = self._id_to_photo.get(int(rid), "")
                if photo_id:
                    results.append((int(rid), photo_id, float(score)))
            return results

    def remove_photo(self, photo_id: str) -> int:
        with self._lock:
            rids = self._photo_to_ids.pop(photo_id, [])
            if not rids:
                return 0
            for rid in rids:
                self._id_to_photo.pop(rid, None)
            if hasattr(self._index, "remove_ids"):
                try:
                    self._index.remove_ids(np.asarray(rids, dtype=np.int64))
                    return len(rids)
                except RuntimeError:
                    pass
            return len(rids)

    def save(self, directory: Path) -> tuple[Path, Path]:
        directory.mkdir(parents=True, exist_ok=True)
        faiss_path = directory / "faces.faiss"
        map_path = directory / "face_map.json"
        with self._lock:
            faiss.write_index(self._index, str(faiss_path))
            payload = {
                "dim": self.dim,
                "index_type": self.index_type,
                "ntotal": int(self._index.ntotal),
                "id_to_photo": {str(k): v for k, v in self._id_to_photo.items()},
            }
            map_path.write_text(json.dumps(payload), encoding="utf-8")
        return faiss_path, map_path

    @classmethod
    def load(cls, directory: Path) -> FaissVectorStore:
        faiss_path = directory / "faces.faiss"
        map_path = directory / "face_map.json"
        meta = json.loads(map_path.read_text(encoding="utf-8"))
        store = cls(dim=int(meta["dim"]), index_type=meta.get("index_type", "flat"))
        store._index = faiss.read_index(str(faiss_path))
        store._id_to_photo = {int(k): v for k, v in meta["id_to_photo"].items()}
        for rid, pid in store._id_to_photo.items():
            store._photo_to_ids.setdefault(pid, []).append(rid)
        return store
