"""Stateless worker index cache with checksum verification and hot-reload."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Optional

from packages.mysnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.mysnap_core.index.bundle import IndexBundleManager
from packages.mysnap_core.index.faiss_store import FaissVectorStore
from packages.mysnap_core.storage.base import ObjectStore


class WorkerIndexManager:
    """Loads, verifies, caches, and hot-swaps event FAISS indexes in search workers."""

    def __init__(
        self,
        *,
        local_index_dir: Path,
        object_store: ObjectStore,
        metadata_store: SQLiteMetadataStore,
        expected_model_version: str,
    ) -> None:
        self.expected_model_version = expected_model_version
        self.db = metadata_store
        self.bundle_mgr = IndexBundleManager(
            local_index_dir=local_index_dir,
            object_store=object_store,
            metadata_store=metadata_store,
        )
        self._cache: dict[str, tuple[str, FaissVectorStore, float]] = {}
        self._lock = threading.RLock()

    def get_index(self, event_id: str) -> tuple[FaissVectorStore, str]:
        event = self.db.get_event(event_id)
        if not event or not event.index_version:
            raise RuntimeError(f"Event {event_id} has no active published FAISS index")
        target_version = event.index_version

        with self._lock:
            cached = self._cache.get(event_id)
            if cached and cached[0] == target_version:
                return cached[1], target_version

        versions = {v.version: v for v in self.db.list_index_versions(event_id)}
        ver_meta = versions.get(target_version)
        checksum = ver_meta.checksum if ver_meta else None

        store = self.bundle_mgr.load_verified_bundle(
            event_id=event_id,
            version=target_version,
            expected_model_version=self.expected_model_version,
            expected_checksum=checksum,
        )
        with self._lock:
            self._cache[event_id] = (target_version, store, time.monotonic())
        return store, target_version

    def invalidate(self, event_id: str) -> None:
        with self._lock:
            self._cache.pop(event_id, None)

    def loaded_summary(self) -> dict[str, dict[str, object]]:
        with self._lock:
            return {
                eid: {"version": ver, "vectors": store.ntotal}
                for eid, (ver, store, _) in self._cache.items()
            }
