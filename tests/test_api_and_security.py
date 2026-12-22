"""End-to-end API, Auth/RBAC, privacy purge, idempotency, rate limit, and download auth tests."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from fastapi.testclient import TestClient

from packages.eventsnap_core.db.models import Event
from services.api.main import create_app
from services.api.queue import LocalSearchQueue, SearchQueueMessage
from services.local_indexer.local_source import LocalFolderSource
from services.local_indexer.pipeline import LocalIndexingPipeline


def _seed_indexed_event(tmp_path: Path, test_settings, sqlite_db, local_store, sface_recognition):
    photos_dir = tmp_path / "seed_photos"
    photos_dir.mkdir(exist_ok=True)
    shutil.copy2("apps/web/public/images/showcase-selfie.jpg", photos_dir / "portrait.jpg")
    shutil.copy2("apps/web/public/images/showcase-couple.jpg", photos_dir / "couple.jpg")
    evt = sqlite_db.create_event(Event(name="API Gala", slug="api-gala", event_date="2026-12-23"))
    pipeline = LocalIndexingPipeline(
        settings=test_settings,
        metadata_store=sqlite_db,
        object_store=local_store,
        recognition=sface_recognition,
    )
    pipeline.run(event_id=evt.id, sources=LocalFolderSource(photos_dir).iter_photos(), total_hint=2)
    return evt


def test_full_guest_search_privacy_download_and_rbac(
    tmp_path: Path, test_settings, sqlite_db, local_store, sface_recognition
):
    evt = _seed_indexed_event(tmp_path, test_settings, sqlite_db, local_store, sface_recognition)
    app = create_app(
        settings=test_settings,
        metadata_store=sqlite_db,
        object_store=local_store,
        recognition=sface_recognition,
        start_embedded_worker=True,
    )

    with TestClient(app) as client:
        # 1. Consent must be explicitly accepted
        bad_ses = client.post(
            "/api/v1/guest/sessions",
            json={"event_slug": evt.slug, "consent_accepted": False},
        )
        assert bad_ses.status_code == 400

        ses_resp = client.post(
            "/api/v1/guest/sessions",
            json={"event_slug": evt.slug, "consent_accepted": True},
        )
        assert ses_resp.status_code == 200
        guest_token = ses_resp.json()["token"]
        guest_headers = {"Authorization": f"Bearer {guest_token}"}

        # 2. Guest cannot access admin routes (RBAC)
        rbac_check = client.get("/api/v1/admin/overview", headers=guest_headers)
        assert rbac_check.status_code == 403

        # 3. Validate selfie
        selfie_bytes = Path("apps/web/public/images/showcase-selfie.jpg").read_bytes()
        val_resp = client.post(
            "/api/v1/guest/selfie/validate",
            headers=guest_headers,
            files={"file": ("selfie.jpg", selfie_bytes, "image/jpeg")},
        )
        assert val_resp.status_code == 200
        assert val_resp.json()["status"] == "ready"
        assert len(val_resp.json()["usable_faces"]) == 1

        # 4. Submit search + verify idempotency deduplication
        s1 = client.post(
            "/api/v1/guest/search",
            headers={**guest_headers, "X-Idempotency-Key": "same-key-1"},
            files={"file": ("selfie.jpg", selfie_bytes, "image/jpeg")},
        )
        assert s1.status_code == 202
        job_id = s1.json()["job_id"]

        s2 = client.post(
            "/api/v1/guest/search",
            headers={**guest_headers, "X-Idempotency-Key": "same-key-1"},
            files={"file": ("selfie.jpg", selfie_bytes, "image/jpeg")},
        )
        assert s2.status_code == 202
        assert s2.json()["deduplicated"] is True
        assert s2.json()["job_id"] == job_id

        # 5. Wait for async worker completion
        status_data = None
        for _ in range(40):
            r = client.get(f"/api/v1/guest/search/{job_id}", headers=guest_headers)
            status_data = r.json()
            if status_data["status"] in ("completed", "failed"):
                break
            time.sleep(0.1)
        assert status_data is not None and status_data["status"] == "completed"
        assert status_data["match_count"] >= 1

        # 6. Verify temporary selfie was purged immediately
        assert local_store.list_keys("tmp_selfies") == []

        # 7. Results must NOT expose embeddings and must provide signed thumbnail URLs
        results = client.get(f"/api/v1/guest/search/{job_id}/results", headers=guest_headers).json()
        assert len(results["items"]) >= 1
        first_item = results["items"][0]
        assert "embedding" not in first_item
        photo_id = first_item["photo_id"]

        # 8. Authorized guest gets signed original URL; another guest gets 403
        dl_ok = client.post(f"/api/v1/guest/downloads/photo/{photo_id}", headers=guest_headers)
        assert dl_ok.status_code == 200
        signed_url = dl_ok.json()["download_url"]
        file_dl = client.get(signed_url)
        assert file_dl.status_code == 200
        assert len(file_dl.content) > 1000

        other_ses = client.post(
            "/api/v1/guest/sessions",
            json={"event_slug": evt.slug, "consent_accepted": True},
        ).json()["token"]
        dl_forbid = client.post(
            f"/api/v1/guest/downloads/photo/{photo_id}",
            headers={"Authorization": f"Bearer {other_ses}"},
        )
        assert dl_forbid.status_code == 403

        # 9. Admin login & overview
        bad_admin = client.post(
            "/api/v1/admin/login", json={"username": "admin", "password": "wrong"}
        )
        assert bad_admin.status_code == 401
        good_admin = client.post(
            "/api/v1/admin/login",
            json={"username": "admin", "password": test_settings.admin_password},
        )
        assert good_admin.status_code == 200
        admin_hdr = {"Authorization": f"Bearer {good_admin.json()['token']}"}
        ov = client.get("/api/v1/admin/overview", headers=admin_hdr)
        assert ov.status_code == 200
        assert ov.json()["metrics"]["total_searches"] >= 1

        # 10. Bulk ZIP download authorization & creation
        zip_start = client.post(
            "/api/v1/guest/downloads/zip",
            headers=guest_headers,
            json={"search_job_id": job_id, "download_all": True},
        )
        assert zip_start.status_code == 202
        zip_id = zip_start.json()["download_job_id"]
        zip_state = None
        for _ in range(40):
            zr = client.get(f"/api/v1/guest/downloads/zip/{zip_id}", headers=guest_headers)
            zip_state = zr.json()
            if zip_state["status"] in ("ready", "failed"):
                break
            time.sleep(0.1)
        assert zip_state is not None and zip_state["status"] == "ready"
        assert zip_state["download_url"]
        zip_bytes = client.get(zip_state["download_url"]).content
        assert zip_bytes[:2] == b"PK"

        # 11. Admin delete photo also removes embeddings
        del_resp = client.delete(
            f"/api/v1/admin/events/{evt.id}/photos/{photo_id}", headers=admin_hdr
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True


def test_rate_limiting_returns_429(test_settings, sqlite_db, local_store, sface_recognition):
    from services.api.rate_limit import SlidingWindowRateLimiter
    import pytest
    from fastapi import HTTPException

    limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=60)
    limiter.check("guest:1")
    limiter.check("guest:1")
    with pytest.raises(HTTPException) as exc:
        limiter.check("guest:1")
    assert exc.value.status_code == 429


def test_queue_retry_and_dead_letter_routing():
    q = LocalSearchQueue()
    msg = SearchQueueMessage(
        job_id="job_1",
        session_id="ses_1",
        event_id="evt_1",
        selfie_object_key="tmp/selfie.jpg",
        similarity_threshold=0.42,
    )
    q.enqueue(msg)
    item1 = q.receive(timeout_seconds=1)
    assert item1 is not None
    assert q.fail_or_retry(item1[0], item1[1], max_attempts=2) is True  # retried (attempt 2)
    item2 = q.receive(timeout_seconds=1)
    assert item2 is not None
    assert q.fail_or_retry(item2[0], item2[1], max_attempts=2) is False  # moved to DLQ
    assert q.stats()["dlq"] == 1
