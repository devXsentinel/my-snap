"""Versioned SQLite database migrations for EventSnap AI."""

from __future__ import annotations

import sqlite3
from typing import Callable

MIGRATIONS: list[tuple[int, str, str]] = [
    (
        1,
        "initial_schema",
        """
        CREATE TABLE IF NOT EXISTS events (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT NOT NULL UNIQUE,
            event_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            photo_count INTEGER NOT NULL DEFAULT 0,
            indexed_face_count INTEGER NOT NULL DEFAULT 0,
            index_version TEXT,
            similarity_threshold REAL NOT NULL DEFAULT 0.42,
            retention_hours INTEGER NOT NULL DEFAULT 720,
            source_type TEXT NOT NULL DEFAULT 'local',
            source_ref TEXT,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS photos (
            id TEXT PRIMARY KEY,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            original_filename TEXT NOT NULL,
            drive_file_id TEXT,
            r2_object_key TEXT,
            local_path TEXT,
            content_hash TEXT NOT NULL,
            width INTEGER NOT NULL DEFAULT 0,
            height INTEGER NOT NULL DEFAULT 0,
            file_size INTEGER NOT NULL DEFAULT 0,
            thumbnail_key TEXT,
            indexing_status TEXT NOT NULL DEFAULT 'pending',
            face_count INTEGER NOT NULL DEFAULT 0,
            error_message TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_photos_event_status ON photos(event_id, indexing_status);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_photos_event_hash ON photos(event_id, content_hash);
        CREATE INDEX IF NOT EXISTS idx_photos_event_drive ON photos(event_id, drive_file_id);

        CREATE TABLE IF NOT EXISTS faces (
            id TEXT PRIMARY KEY,
            photo_id TEXT NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            bbox_x INTEGER NOT NULL,
            bbox_y INTEGER NOT NULL,
            bbox_w INTEGER NOT NULL,
            bbox_h INTEGER NOT NULL,
            embedding_reference INTEGER NOT NULL,
            detection_quality REAL NOT NULL,
            blur_score REAL NOT NULL DEFAULT 0.0,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_faces_event_ref ON faces(event_id, embedding_reference);
        CREATE INDEX IF NOT EXISTS idx_faces_photo ON faces(photo_id);

        CREATE TABLE IF NOT EXISTS guest_sessions (
            id TEXT PRIMARY KEY,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            consent_timestamp TEXT NOT NULL,
            consent_ip_hash TEXT,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_sessions_event ON guest_sessions(event_id);

        CREATE TABLE IF NOT EXISTS search_jobs (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES guest_sessions(id) ON DELETE CASCADE,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'queued',
            idempotency_key TEXT NOT NULL,
            submitted_at TEXT NOT NULL,
            started_at TEXT,
            completed_at TEXT,
            error_message TEXT,
            match_count INTEGER NOT NULL DEFAULT 0
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_session_idem ON search_jobs(session_id, idempotency_key);
        CREATE INDEX IF NOT EXISTS idx_jobs_event_status ON search_jobs(event_id, status);

        CREATE TABLE IF NOT EXISTS search_results (
            id TEXT PRIMARY KEY,
            search_job_id TEXT NOT NULL REFERENCES search_jobs(id) ON DELETE CASCADE,
            photo_id TEXT NOT NULL REFERENCES photos(id) ON DELETE CASCADE,
            similarity_score REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_results_job_score ON search_results(search_job_id, similarity_score DESC);

        CREATE TABLE IF NOT EXISTS index_versions (
            id TEXT PRIMARY KEY,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            version TEXT NOT NULL,
            artifact_location TEXT NOT NULL,
            checksum TEXT NOT NULL,
            model_version TEXT NOT NULL,
            face_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'building'
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_index_event_ver ON index_versions(event_id, version);

        CREATE TABLE IF NOT EXISTS download_jobs (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL REFERENCES guest_sessions(id) ON DELETE CASCADE,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            photo_ids_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'queued',
            zip_object_key TEXT,
            file_size INTEGER NOT NULL DEFAULT 0,
            expires_at TEXT,
            error_message TEXT,
            created_at TEXT NOT NULL,
            completed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id TEXT PRIMARY KEY,
            actor_type TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            event_id TEXT,
            action TEXT NOT NULL,
            details_json TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_audit_event_time ON audit_logs(event_id, created_at DESC);
        """,
    ),
    (
        2,
        "indexer_runs_and_downloads_telemetry",
        """
        CREATE TABLE IF NOT EXISTS indexing_runs (
            id TEXT PRIMARY KEY,
            event_id TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
            status TEXT NOT NULL DEFAULT 'running',
            total_discovered INTEGER NOT NULL DEFAULT 0,
            processed_count INTEGER NOT NULL DEFAULT 0,
            indexed_faces_count INTEGER NOT NULL DEFAULT 0,
            skipped_count INTEGER NOT NULL DEFAULT 0,
            failed_count INTEGER NOT NULL DEFAULT 0,
            current_batch INTEGER NOT NULL DEFAULT 0,
            images_per_sec REAL NOT NULL DEFAULT 0.0,
            model_version TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            completed_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_runs_event ON indexing_runs(event_id, started_at DESC);

        CREATE TABLE IF NOT EXISTS download_events (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            event_id TEXT NOT NULL,
            photo_id TEXT,
            download_type TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_downloads_event ON download_events(event_id, created_at DESC);
        """,
    ),
]


def run_sqlite_migrations(conn: sqlite3.Connection) -> list[int]:
    """Apply pending SQLite migrations idempotently and return applied version numbers."""
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        """
    )
    rows = conn.execute("SELECT version FROM schema_migrations").fetchall()
    applied = {int(r[0]) for r in rows}
    newly_applied: list[int] = []
    for version, name, sql in MIGRATIONS:
        if version in applied:
            continue
        with conn:
            conn.executescript(sql)
            conn.execute(
                "INSERT INTO schema_migrations (version, name) VALUES (?, ?)",
                (version, name),
            )
        newly_applied.append(version)
    return newly_applied
