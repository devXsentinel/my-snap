"""Abstract object storage interface for originals, thumbnails, index bundles, and ZIPs."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional


class ObjectStore(ABC):
    """Unified object storage interface (Cloudflare R2 or local filesystem)."""

    @abstractmethod
    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None: ...

    @abstractmethod
    def put_file(self, key: str, local_path: Path, content_type: str = "application/octet-stream") -> None: ...

    @abstractmethod
    def get_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    def download_file(self, key: str, destination: Path) -> Path: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def list_keys(self, prefix: str) -> list[str]: ...

    @abstractmethod
    def generate_signed_url(
        self,
        key: str,
        *,
        expires_in_seconds: int = 120,
        download_filename: Optional[str] = None,
    ) -> str: ...
