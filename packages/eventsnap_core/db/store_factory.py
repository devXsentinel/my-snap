"""Factory for MetadataStore instances."""

from __future__ import annotations

from functools import lru_cache

from packages.eventsnap_core.config import Settings, get_settings
from packages.eventsnap_core.db.base import MetadataStore
from packages.eventsnap_core.db.dynamodb_repo import DynamoDBMetadataStore
from packages.eventsnap_core.db.sqlite_repo import SQLiteMetadataStore


def create_metadata_store(settings: Settings | None = None) -> MetadataStore:
    cfg = settings or get_settings()
    if cfg.metadata_backend == "dynamodb":
        return DynamoDBMetadataStore(
            region_name=cfg.aws_region,
            table_prefix=cfg.dynamodb_table_prefix,
        )
    return SQLiteMetadataStore(cfg.sqlite_path)


@lru_cache(maxsize=1)
def get_metadata_store() -> MetadataStore:
    return create_metadata_store()
