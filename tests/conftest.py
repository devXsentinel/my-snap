"""Shared pytest fixtures for EventSnap AI."""

from __future__ import annotations

from pathlib import Path

import pytest

from packages.eventsnap_core.config import Settings
from packages.eventsnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.eventsnap_core.recognition.factory import create_recognition_service
from packages.eventsnap_core.storage.local_store import LocalObjectStore


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    cfg = Settings(
        env="development",
        storage_backend="local",
        metadata_backend="sqlite",
        queue_backend="local",
        data_dir=tmp_path / "data",
        sqlite_path=tmp_path / "data" / "eventsnap.db",
        models_dir=Path("./data/models").resolve(),
        index_dir=tmp_path / "data" / "indexes",
        temp_dir=tmp_path / "data" / "tmp",
        local_objects_dir=tmp_path / "data" / "objects",
        recognition_backend="yunet_sface",
        use_gpu=False,
        jwt_secret="pytest-super-secret-key-at-least-32-characters-long",
        admin_username="admin",
        admin_password="test-admin-password",
        rate_limit_searches_per_min=20,
    )
    cfg.ensure_directories()
    return cfg


@pytest.fixture()
def sqlite_db(test_settings: Settings) -> SQLiteMetadataStore:
    return SQLiteMetadataStore(test_settings.sqlite_path)


@pytest.fixture()
def local_store(test_settings: Settings) -> LocalObjectStore:
    return LocalObjectStore(test_settings.local_objects_dir, test_settings.jwt_secret)


@pytest.fixture(scope="session")
def sface_recognition():
    cfg = Settings(
        models_dir=Path("./data/models").resolve(),
        recognition_backend="yunet_sface",
        use_gpu=False,
        min_blur_variance=10.0,
    )
    return create_recognition_service(cfg, auto_download=False)
