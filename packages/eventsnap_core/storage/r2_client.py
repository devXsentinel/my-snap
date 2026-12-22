"""Cloudflare R2 (S3-compatible) ObjectStore with private presigned URLs."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Optional

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from packages.eventsnap_core.config import Settings, get_settings
from packages.eventsnap_core.storage.base import ObjectStore
from packages.eventsnap_core.storage.local_store import LocalObjectStore


class R2ObjectStore(ObjectStore):
    """Cloudflare R2 private object storage via boto3 S3 API."""

    def __init__(
        self,
        *,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        bucket_name: str,
        thumbnails_public_url: str = "",
    ) -> None:
        self.bucket_name = bucket_name
        self.thumbnails_public_url = thumbnails_public_url.rstrip("/")
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            region_name="auto",
            config=Config(signature_version="s3v4", retries={"max_attempts": 4, "mode": "standard"}),
        )

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
        self._client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def put_file(self, key: str, local_path: Path, content_type: str = "application/octet-stream") -> None:
        self._client.upload_file(
            str(local_path),
            self.bucket_name,
            key,
            ExtraArgs={"ContentType": content_type},
        )

    def get_bytes(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=self.bucket_name, Key=key)
        return resp["Body"].read()

    def download_file(self, key: str, destination: Path) -> Path:
        destination.parent.mkdir(parents=True, exist_ok=True)
        self._client.download_file(self.bucket_name, key, str(destination))
        return destination

    def exists(self, key: str) -> bool:
        try:
            self._client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except ClientError:
            return False

    def delete(self, key: str) -> None:
        self._client.delete_object(Bucket=self.bucket_name, Key=key)

    def list_keys(self, prefix: str) -> list[str]:
        keys: list[str] = []
        paginator = self._client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket_name, Prefix=prefix):
            for obj in page.get("Contents", []):
                keys.append(obj["Key"])
        return keys

    def generate_signed_url(
        self,
        key: str,
        *,
        expires_in_seconds: int = 120,
        download_filename: Optional[str] = None,
    ) -> str:
        if not download_filename and self.thumbnails_public_url and key.startswith("thumbnails/"):
            return f"{self.thumbnails_public_url}/{key}"
        params: dict[str, str] = {"Bucket": self.bucket_name, "Key": key}
        if download_filename:
            safe_name = download_filename.replace('"', "")
            params["ResponseContentDisposition"] = f'attachment; filename="{safe_name}"'
        return self._client.generate_presigned_url(
            "get_object",
            Params=params,
            ExpiresIn=expires_in_seconds,
        )


def create_object_store(settings: Settings | None = None) -> ObjectStore:
    cfg = settings or get_settings()
    if cfg.storage_backend == "r2":
        if not cfg.r2_endpoint_url or not cfg.r2_access_key_id:
            raise RuntimeError("EVENTSNAP_STORAGE_BACKEND=r2 requires R2 endpoint and credentials")
        return R2ObjectStore(
            endpoint_url=cfg.r2_endpoint_url,
            access_key_id=cfg.r2_access_key_id,
            secret_access_key=cfg.r2_secret_access_key,
            bucket_name=cfg.r2_bucket_name,
            thumbnails_public_url=cfg.r2_thumbnails_public_url,
        )
    return LocalObjectStore(cfg.local_objects_dir, cfg.jwt_secret)


@lru_cache(maxsize=1)
def get_object_store() -> ObjectStore:
    return create_object_store()
