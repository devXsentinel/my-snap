"""Tests for SQLite repository, deduplication, corrupt image handling, and local indexer."""

from __future__ import annotations

import shutil
from pathlib import Path

from packages.eventsnap_core.db.models import Event, IndexingStatus, Photo
from services.local_indexer.local_source import LocalFolderSource
from services.local_indexer.pipeline import LocalIndexingPipeline


def test_photo_deduplication_by_hash_and_drive_id(sqlite_db):
    evt = sqlite_db.create_event(Event(name="Dedup Test", slug="dedup-test", event_date="2026-12-23"))
    p1 = Photo(
        event_id=evt.id,
        original_filename="img1.jpg",
        drive_file_id="drv_123",
        content_hash="abc123",
    )
    saved1, created1 = sqlite_db.upsert_photo(p1)
    assert created1 is True

    p2 = Photo(
        event_id=evt.id,
        original_filename="img1_copy.jpg",
        drive_file_id="drv_999",
        content_hash="abc123",
    )
    saved2, created2 = sqlite_db.upsert_photo(p2)
    assert created2 is False
    assert saved2.id == saved1.id


def test_local_indexing_pipeline_and_retry_failed(
    tmp_path: Path, test_settings, sqlite_db, local_store, sface_recognition
):
    photos_dir = tmp_path / "event_photos"
    photos_dir.mkdir()
    shutil.copy2("apps/web/public/images/showcase-selfie.jpg", photos_dir / "guest1.jpg")
    shutil.copy2("apps/web/public/images/showcase-couple.jpg", photos_dir / "couple.jpg")
    (photos_dir / "corrupt.jpg").write_bytes(b"not-a-valid-jpeg-file")

    evt = sqlite_db.create_event(Event(name="Pipeline Test", slug="pipe-test", event_date="2026-12-23"))
    src = LocalFolderSource(photos_dir)
    assert src.count_photos() == 3

    pipeline = LocalIndexingPipeline(
        settings=test_settings,
        metadata_store=sqlite_db,
        object_store=local_store,
        recognition=sface_recognition,
    )
    progress = pipeline.run(event_id=evt.id, sources=src.iter_photos(), total_hint=3)
    assert progress.status == "completed"
    assert progress.processed_images == 3
    assert progress.failed_images == 1
    assert progress.detected_faces >= 2
    assert progress.index_version is not None

    # Resume / re-run skips already indexed valid files
    progress2 = pipeline.run(
        event_id=evt.id,
        sources=LocalFolderSource(photos_dir).iter_photos(),
        total_hint=3,
    )
    assert progress2.skipped_images == 2

    # Fix corrupt file and verify retry-failed works
    shutil.copy2("apps/web/public/images/showcase-keynote.jpg", photos_dir / "corrupt.jpg")
    reset_cnt = sqlite_db.reset_failed_photos(evt.id)
    assert reset_cnt == 1
    failed_list = sqlite_db.list_photos(evt.id, status=IndexingStatus.FAILED)
    assert len(failed_list) == 0


def test_extract_drive_folder_id_formats():
    import pytest
    from services.local_indexer.gdrive_source import extract_drive_folder_id

    assert (
        extract_drive_folder_id("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQr?usp=sharing")
        == "1AbCdEfGhIjKlMnOpQr"
    )
    assert (
        extract_drive_folder_id("https://drive.google.com/drive/u/0/folders/1XyZ9876543210_ab")
        == "1XyZ9876543210_ab"
    )
    assert (
        extract_drive_folder_id("https://drive.google.com/open?id=1AbCdEfGhIjKlMnOpQr")
        == "1AbCdEfGhIjKlMnOpQr"
    )
    assert extract_drive_folder_id("1AbCdEfGhIjKlMnOpQr") == "1AbCdEfGhIjKlMnOpQr"
    with pytest.raises(ValueError):
        extract_drive_folder_id("https://drive.google.com/drive/my-drive")


def test_stream_cleanup_cache_and_cloud_sync_thumbnail_backfill(
    tmp_path: Path, test_settings, sqlite_db, local_store, sface_recognition
):
    from packages.eventsnap_core.storage.local_store import LocalObjectStore
    from services.local_indexer.cloud_sync import CloudSyncService

    cache_dir = tmp_path / "gdrive_cache"
    cache_dir.mkdir()
    cached_img = cache_dir / "drv1_selfie.jpg"
    shutil.copy2("apps/web/public/images/showcase-selfie.jpg", cached_img)

    local_keep_dir = tmp_path / "local_keep"
    local_keep_dir.mkdir()
    kept_img = local_keep_dir / "couple.jpg"
    shutil.copy2("apps/web/public/images/showcase-couple.jpg", kept_img)

    evt = sqlite_db.create_event(Event(name="Stream Sync", slug="stream-sync", event_date="2026-12-23"))
    pipeline = LocalIndexingPipeline(
        settings=test_settings,
        metadata_store=sqlite_db,
        object_store=local_store,
        recognition=sface_recognition,
    )
    from services.local_indexer.local_source import SourcePhoto

    prog = pipeline.run(
        event_id=evt.id,
        sources=iter(
            [
                SourcePhoto(filename="drv1_selfie.jpg", local_path=cached_img, file_size=cached_img.stat().st_size, drive_file_id="drv1"),
                SourcePhoto(filename="couple.jpg", local_path=kept_img, file_size=kept_img.stat().st_size),
            ]
        ),
        total_hint=2,
        upload_originals=True,
        cleanup_cache_dir=cache_dir,
    )
    assert prog.processed_images == 2
    assert not cached_img.exists()  # Drive cache file cleaned after verified upload
    assert kept_img.exists()  # User's local non-cache file preserved

    # Sync to a fresh object store simulating R2 after local indexing: thumbnails must backfill
    r2_sim = LocalObjectStore(tmp_path / "r2_sim", test_settings.jwt_secret)
    sync = CloudSyncService(settings=test_settings, metadata_store=sqlite_db, object_store=r2_sim)
    res = sync.sync_event(evt.id, model_version=sface_recognition.model_version)
    assert res.uploaded_originals == 1  # kept_img still exists locally
    assert res.uploaded_thumbnails >= 1  # backfilled from local_objects_dir / local_path
    assert len(r2_sim.list_keys(f"thumbnails/{evt.id}")) >= 1
