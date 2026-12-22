"""Versioned FAISS index bundle packaging, SHA-256 verification, deployment, and rollback."""

from __future__ import annotations

import hashlib
import json
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from packages.eventsnap_core.db.base import MetadataStore
from packages.eventsnap_core.db.models import IndexVersion, IndexVersionStatus
from packages.eventsnap_core.index.faiss_store import FaissVectorStore
from packages.eventsnap_core.storage.base import ObjectStore


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class IndexBundleManager:
    """Packages, verifies, uploads, loads, and rolls back versioned FAISS bundles."""

    def __init__(
        self,
        *,
        local_index_dir: Path,
        object_store: ObjectStore,
        metadata_store: MetadataStore,
    ) -> None:
        self.local_index_dir = Path(local_index_dir)
        self.object_store = object_store
        self.metadata_store = metadata_store

    def export_and_publish(
        self,
        *,
        event_id: str,
        vector_store: FaissVectorStore,
        model_version: str,
        version: Optional[str] = None,
        activate: bool = True,
    ) -> IndexVersion:
        ver = version or datetime.now(timezone.utc).strftime("v%Y%m%d%H%M%S")
        bundle_dir = self.local_index_dir / event_id / ver
        bundle_dir.mkdir(parents=True, exist_ok=True)

        faiss_path, map_path = vector_store.save(bundle_dir)
        manifest = {
            "event_id": event_id,
            "version": ver,
            "model_version": model_version,
            "embedding_dim": vector_store.dim,
            "index_type": vector_store.index_type,
            "face_count": vector_store.ntotal,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "files": {
                "faces.faiss": _sha256(faiss_path),
                "face_map.json": _sha256(map_path),
            },
        }
        manifest_path = bundle_dir / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        tar_path = bundle_dir / "bundle.tar.gz"
        with tarfile.open(tar_path, "w:gz") as tar:
            tar.add(faiss_path, arcname="faces.faiss")
            tar.add(map_path, arcname="face_map.json")
            tar.add(manifest_path, arcname="manifest.json")

        bundle_sha256 = _sha256(tar_path)
        object_key = f"indexes/{event_id}/{ver}/bundle.tar.gz"
        self.object_store.put_file(object_key, tar_path, content_type="application/gzip")

        idx_record = IndexVersion(
            event_id=event_id,
            version=ver,
            artifact_location=object_key,
            checksum=bundle_sha256,
            model_version=model_version,
            face_count=vector_store.ntotal,
            status=IndexVersionStatus.VERIFIED,
        )
        self.metadata_store.save_index_version(idx_record)
        if activate:
            activated = self.metadata_store.activate_index_version(event_id, ver)
            if activated:
                return activated
        return idx_record

    def load_verified_bundle(
        self,
        *,
        event_id: str,
        version: str,
        expected_model_version: str,
        expected_checksum: Optional[str] = None,
    ) -> FaissVectorStore:
        cache_dir = self.local_index_dir / "worker_cache" / event_id / version
        tar_path = cache_dir / "bundle.tar.gz"
        if not (cache_dir / "faces.faiss").is_file() or not (cache_dir / "manifest.json").is_file():
            cache_dir.mkdir(parents=True, exist_ok=True)
            object_key = f"indexes/{event_id}/{version}/bundle.tar.gz"
            self.object_store.download_file(object_key, tar_path)
            if expected_checksum and _sha256(tar_path) != expected_checksum:
                raise ValueError(f"Checksum mismatch for index bundle {event_id}/{version}")
            with tarfile.open(tar_path, "r:gz") as tar:
                tar.extractall(cache_dir, filter="data")

        manifest = json.loads((cache_dir / "manifest.json").read_text(encoding="utf-8"))
        if manifest["model_version"] != expected_model_version:
            raise ValueError(
                f"Model incompatibility: bundle uses {manifest['model_version']}, "
                f"worker runs {expected_model_version}"
            )
        for fname, expected_hash in manifest["files"].items():
            fpath = cache_dir / fname
            if not fpath.is_file() or _sha256(fpath) != expected_hash:
                raise ValueError(f"Corrupted index file {fname} in {event_id}/{version}")
        return FaissVectorStore.load(cache_dir)

    def rollback(self, event_id: str, target_version: str) -> Optional[IndexVersion]:
        return self.metadata_store.activate_index_version(event_id, target_version)
