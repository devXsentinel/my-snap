"""Seed a local demo event from sample photos for immediate Guest & Admin UI testing."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.eventsnap_core.config import get_settings
from packages.eventsnap_core.db.models import Event
from packages.eventsnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.eventsnap_core.recognition.factory import create_recognition_service
from packages.eventsnap_core.storage.r2_client import create_object_store
from services.local_indexer.local_source import LocalFolderSource
from services.local_indexer.pipeline import LocalIndexingPipeline


def main() -> None:
    cfg = get_settings()
    db = SQLiteMetadataStore(cfg.sqlite_path)
    storage = create_object_store(cfg)
    rec = create_recognition_service(cfg, auto_download=True)

    demo_dir = cfg.data_dir / "demo_event_photos"
    demo_dir.mkdir(parents=True, exist_ok=True)
    for img in Path("apps/web/public/images").glob("*.jpg"):
        shutil.copy2(img, demo_dir / img.name)

    evt = db.get_event_by_slug("demo-gala-2026")
    if not evt:
        evt = db.create_event(
            Event(
                name="MY SNAP Demo Gala 2026",
                slug="demo-gala-2026",
                event_date="2026-12-23",
                source_type="local",
                source_ref=str(demo_dir.resolve()),
            )
        )

    pipeline = LocalIndexingPipeline(
        settings=cfg, metadata_store=db, object_store=storage, recognition=rec
    )
    res = pipeline.run(
        event_id=evt.id,
        sources=LocalFolderSource(demo_dir).iter_photos(),
        total_hint=len(list(demo_dir.glob("*.jpg"))),
    )
    print(f"Seeded event '{evt.slug}' (id={evt.id}): faces={res.detected_faces}, version={res.index_version}")


if __name__ == "__main__":
    main()
