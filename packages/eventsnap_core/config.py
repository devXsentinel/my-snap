"""Core configuration management for EventSnap AI."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="EVENTSNAP_",
        extra="ignore",
    )

    env: Literal["development", "staging", "production"] = "development"
    storage_backend: Literal["local", "r2"] = "local"
    metadata_backend: Literal["sqlite", "dynamodb"] = "sqlite"
    queue_backend: Literal["local", "sqs"] = "local"

    # Paths
    data_dir: Path = Path("./data")
    sqlite_path: Path = Path("./data/eventsnap.db")
    models_dir: Path = Path("./data/models")
    index_dir: Path = Path("./data/indexes")
    temp_dir: Path = Path("./data/tmp")
    local_objects_dir: Path = Path("./data/objects")

    # Face recognition engine
    recognition_backend: Literal["yunet_auraface", "yunet_sface"] = "yunet_auraface"
    use_gpu: bool = True
    detection_confidence: float = Field(default=0.75, ge=0.1, le=0.99)
    selfie_detection_confidence: float = Field(default=0.80, ge=0.1, le=0.99)
    min_face_size_px: int = Field(default=40, ge=16, le=512)
    selfie_min_face_size_px: int = Field(default=80, ge=24, le=512)
    min_blur_variance: float = Field(default=35.0, ge=0.0)
    similarity_threshold: float = Field(default=0.42, ge=0.0, le=1.0)
    top_k_matches: int = Field(default=500, ge=1, le=5000)

    # Local indexer tuning
    index_batch_size: int = Field(default=32, ge=1, le=256)
    index_concurrency: int = Field(default=4, ge=1, le=32)
    thumbnail_max_size: int = Field(default=720, ge=128, le=2048)
    thumbnail_quality: int = Field(default=82, ge=30, le=98)

    # Security & Auth
    jwt_secret: str = "dev-insecure-secret-change-in-production-min-32-chars"
    admin_username: str = "admin"
    admin_password: str = "change-me-admin-password"
    guest_session_ttl_hours: int = Field(default=24, ge=1, le=168)
    signed_url_ttl_seconds: int = Field(default=120, ge=30, le=3600)
    zip_ttl_seconds: int = Field(default=900, ge=60, le=86400)
    rate_limit_searches_per_min: int = Field(default=12, ge=1, le=600)

    # Google Drive OAuth (Local Indexer)
    gdrive_client_secrets: Path = Path("./secrets/google_oauth_client.json")
    gdrive_token_path: Path = Path("./secrets/google_token.json")

    # Cloudflare R2
    r2_account_id: str = ""
    r2_endpoint_url: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket_name: str = "eventsnap-private"
    r2_thumbnails_public_url: str = ""

    # AWS
    aws_region: str = "ap-south-1"
    sqs_queue_url: str = ""
    sqs_dlq_url: str = ""
    dynamodb_table_prefix: str = "eventsnap_prod_"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ensure_directories(self) -> None:
        """Create required local runtime directories safely."""
        for directory in (
            self.data_dir,
            self.sqlite_path.parent,
            self.models_dir,
            self.index_dir,
            self.temp_dir,
            self.local_objects_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    settings = Settings()
    settings.ensure_directories()
    return settings
