"""Local filesystem ObjectStore with HMAC-SHA256 signed URLs for zero-cloud execution."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import shutil
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode

from packages.mysnap_core.storage.base import ObjectStore


class LocalObjectStore(ObjectStore):
    """Stores objects on local disk and issues HMAC-signed URLs verified by FastAPI."""

    def __init__(self, root_dir: Path | str, signing_secret: str) -> None:
        p = Path(root_dir)
        p.mkdir(parents=True, exist_ok=True)
        self.root_dir = p.resolve()
        self._secret = signing_secret.encode("utf-8")

    def _resolve(self, key: str) -> Path:
        clean_key = key.replace("\\", "/").lstrip("/")
        parts = [part for part in clean_key.split("/") if part and part != "."]
        if any(part == ".." for part in parts):
            raise ValueError(f"Invalid object key: {key}")
        target = self.root_dir.joinpath(*parts) if parts else self.root_dir
        if not target.is_relative_to(self.root_dir):
            raise ValueError(f"Invalid object key: {key}")
        return target

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)

    def put_file(self, key: str, local_path: Path, content_type: str = "application/octet-stream") -> None:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        shutil.copy2(local_path, tmp)
        tmp.replace(target)

    def get_bytes(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def download_file(self, key: str, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self._resolve(key), destination)
        return destination

    def exists(self, key: str) -> bool:
        return self._resolve(key).is_file()

    def delete(self, key: str) -> None:
        target = self._resolve(key)
        if target.exists():
            target.unlink()

    def list_keys(self, prefix: str) -> list[str]:
        base = self._resolve(prefix)
        if not base.exists():
            return []
        if base.is_file():
            return [prefix]
        return [
            p.relative_to(self.root_dir).as_posix()
            for p in base.rglob("*")
            if p.is_file()
        ]

    def generate_signed_url(
        self,
        key: str,
        *,
        expires_in_seconds: int = 120,
        download_filename: Optional[str] = None,
    ) -> str:
        exp = int(time.time()) + expires_in_seconds
        payload = {"k": key, "exp": exp, "dl": download_filename or ""}
        raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
        sig = hmac.new(self._secret, raw.encode("ascii"), hashlib.sha256).hexdigest()
        params = {"token": raw, "sig": sig}
        return f"/api/v1/storage/object?{urlencode(params)}"

    def verify_signed_token(self, token: str, sig: str) -> tuple[str, str]:
        expected = hmac.new(self._secret, token.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            raise PermissionError("Invalid object URL signature")
        payload = json.loads(base64.urlsafe_b64decode(token.encode("ascii")).decode("utf-8"))
        if int(payload["exp"]) < int(time.time()):
            raise PermissionError("Signed object URL has expired")
        return str(payload["k"]), str(payload.get("dl", ""))
