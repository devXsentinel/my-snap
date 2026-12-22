"""Unit tests for face detection, alignment, FAISS vector store, bundles, and calibration."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from packages.eventsnap_core.db.models import Event
from packages.eventsnap_core.index.bundle import IndexBundleManager
from packages.eventsnap_core.index.faiss_store import FaissVectorStore
from packages.eventsnap_core.recognition.alignment import l2_normalize
from packages.eventsnap_core.recognition.calibration import evaluate_similarity_pairs


SAMPLE_SELFIE = Path("apps/web/public/images/showcase-selfie.jpg")
SAMPLE_COUPLE = Path("apps/web/public/images/showcase-couple.jpg")


def test_real_face_detection_alignment_and_embedding(sface_recognition):
    assert SAMPLE_SELFIE.is_file(), "Missing generated sample selfie image"
    img = cv2.imread(str(SAMPLE_SELFIE))
    faces = sface_recognition.detect_faces(img, is_selfie=True, only_usable=True)
    assert len(faces) == 1
    assert faces[0].aligned_crop is not None
    assert faces[0].aligned_crop.shape == (112, 112, 3)

    emb = sface_recognition.generate_embedding(faces[0].aligned_crop)
    assert emb.shape == (sface_recognition.embedding_dim,)
    assert abs(float(np.linalg.norm(emb)) - 1.0) < 1e-4


def test_aurafaces_512d_embedding_pipeline():
    from packages.eventsnap_core.config import Settings
    from packages.eventsnap_core.recognition.factory import create_recognition_service

    cfg = Settings(
        models_dir=Path("./data/models").resolve(),
        recognition_backend="yunet_auraface",
        use_gpu=False,
        min_blur_variance=10.0,
    )
    aura = create_recognition_service(cfg, auto_download=False)
    assert aura.embedding_dim == 512
    img = cv2.imread(str(SAMPLE_SELFIE))
    faces = aura.detect_faces(img, is_selfie=True, only_usable=True)
    assert len(faces) == 1
    emb = aura.generate_embedding(faces[0].aligned_crop)
    assert emb.shape == (512,)
    assert abs(float(np.linalg.norm(emb)) - 1.0) < 1e-4


def test_reject_blurry_or_blank_image(sface_recognition):
    blank = np.zeros((320, 320, 3), dtype=np.uint8)
    assert sface_recognition.detect_faces(blank, is_selfie=True, only_usable=True) == []


def test_faiss_store_add_search_remove_save_load(tmp_path: Path):
    store = FaissVectorStore(dim=128, index_type="flat")
    rng = np.random.default_rng(42)
    vecs = l2_normalize(rng.normal(size=(10, 128)).astype(np.float32))
    ref_ids = list(range(1, 11))
    photo_ids = [f"pho_{i // 2}" for i in range(10)]
    store.add_vectors(ref_ids, vecs, photo_ids)
    assert store.ntotal == 10

    hits = store.search(vecs[0], top_k=5)
    assert hits[0][1] == "pho_0"
    assert hits[0][2] > 0.99

    removed = store.remove_photo("pho_0")
    assert removed == 2
    assert store.ntotal == 8

    save_dir = tmp_path / "faiss_save"
    store.save(save_dir)
    reloaded = FaissVectorStore.load(save_dir)
    assert reloaded.ntotal == 8
    hits_after = reloaded.search(vecs[0], top_k=5)
    assert all(h[1] != "pho_0" for h in hits_after)


def test_bundle_export_verify_and_rollback(test_settings, sqlite_db, local_store, sface_recognition):
    evt = sqlite_db.create_event(Event(name="Bundle Gala", slug="bundle-gala", event_date="2026-12-23"))
    store = FaissVectorStore(dim=sface_recognition.embedding_dim, index_type="flat")
    rng = np.random.default_rng(7)
    vecs = l2_normalize(rng.normal(size=(5, sface_recognition.embedding_dim)).astype(np.float32))
    store.add_vectors([1, 2, 3, 4, 5], vecs, ["p1", "p2", "p3", "p4", "p5"])

    mgr = IndexBundleManager(
        local_index_dir=test_settings.index_dir,
        object_store=local_store,
        metadata_store=sqlite_db,
    )
    v1 = mgr.export_and_publish(
        event_id=evt.id,
        vector_store=store,
        model_version=sface_recognition.model_version,
        version="v1",
        activate=True,
    )
    v2 = mgr.export_and_publish(
        event_id=evt.id,
        vector_store=store,
        model_version=sface_recognition.model_version,
        version="v2",
        activate=True,
    )
    loaded = mgr.load_verified_bundle(
        event_id=evt.id,
        version="v2",
        expected_model_version=sface_recognition.model_version,
        expected_checksum=v2.checksum,
    )
    assert loaded.ntotal == 5

    rolled = mgr.rollback(evt.id, v1.version)
    assert rolled is not None
    assert sqlite_db.get_event(evt.id).index_version == "v1"


def test_calibration_far_frr():
    rng = np.random.default_rng(99)
    base_a = l2_normalize(rng.normal(size=(128,)).astype(np.float32))
    base_b = l2_normalize(rng.normal(size=(128,)).astype(np.float32))
    embs = np.vstack(
        [
            l2_normalize(base_a + 0.05 * rng.normal(size=(128,)).astype(np.float32)),
            l2_normalize(base_a + 0.05 * rng.normal(size=(128,)).astype(np.float32)),
            l2_normalize(base_b + 0.05 * rng.normal(size=(128,)).astype(np.float32)),
            l2_normalize(base_b + 0.05 * rng.normal(size=(128,)).astype(np.float32)),
        ]
    )
    report = evaluate_similarity_pairs(embs, ["A", "A", "B", "B"], model_version="test")
    assert report.genuine_pairs == 2
    assert report.impostor_pairs == 4
    assert report.eer < 0.05
