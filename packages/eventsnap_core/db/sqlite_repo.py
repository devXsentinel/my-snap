"""SQLite implementation of MetadataStore (local master & single-node dev store)."""

from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from packages.eventsnap_core.db.base import MetadataStore
from packages.eventsnap_core.db.migrations import run_sqlite_migrations
from packages.eventsnap_core.db.models import (
    AuditLogEntry,
    BoundingBox,
    DownloadJob,
    DownloadJobStatus,
    Event,
    EventStatus,
    Face,
    GuestSession,
    IndexingStatus,
    IndexVersion,
    IndexVersionStatus,
    Photo,
    SearchJob,
    SearchJobStatus,
    SearchResult,
    new_id,
    utc_now,
)


def _iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.isoformat()


def _parse_dt(val: Optional[str]) -> Optional[datetime]:
    if not val:
        return None
    return datetime.fromisoformat(val)


class SQLiteMetadataStore(MetadataStore):
    """Thread-safe SQLite metadata store using WAL mode and explicit migrations."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 10000;")
        return conn

    def _init_db(self) -> None:
        with self._lock:
            conn = self._connect()
            try:
                run_sqlite_migrations(conn)
            finally:
                conn.close()

    # --- Helpers ---
    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> Event:
        return Event(
            id=row["id"],
            name=row["name"],
            slug=row["slug"],
            event_date=row["event_date"],
            status=EventStatus(row["status"]),
            photo_count=row["photo_count"],
            indexed_face_count=row["indexed_face_count"],
            index_version=row["index_version"],
            similarity_threshold=row["similarity_threshold"],
            retention_hours=row["retention_hours"],
            source_type=row["source_type"],
            source_ref=row["source_ref"],
            created_at=_parse_dt(row["created_at"]) or utc_now(),
        )

    @staticmethod
    def _row_to_photo(row: sqlite3.Row) -> Photo:
        return Photo(
            id=row["id"],
            event_id=row["event_id"],
            original_filename=row["original_filename"],
            drive_file_id=row["drive_file_id"],
            r2_object_key=row["r2_object_key"],
            local_path=row["local_path"],
            content_hash=row["content_hash"],
            width=row["width"],
            height=row["height"],
            file_size=row["file_size"],
            thumbnail_key=row["thumbnail_key"],
            indexing_status=IndexingStatus(row["indexing_status"]),
            face_count=row["face_count"],
            error_message=row["error_message"],
            created_at=_parse_dt(row["created_at"]) or utc_now(),
            updated_at=_parse_dt(row["updated_at"]) or utc_now(),
        )

    @staticmethod
    def _row_to_face(row: sqlite3.Row) -> Face:
        return Face(
            id=row["id"],
            photo_id=row["photo_id"],
            event_id=row["event_id"],
            bounding_box=BoundingBox(
                x=row["bbox_x"],
                y=row["bbox_y"],
                width=row["bbox_w"],
                height=row["bbox_h"],
            ),
            embedding_reference=row["embedding_reference"],
            detection_quality=row["detection_quality"],
            blur_score=row["blur_score"],
            created_at=_parse_dt(row["created_at"]) or utc_now(),
        )

    # --- Events ---
    def create_event(self, event: Event) -> Event:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO events (
                            id, name, slug, event_date, status, photo_count,
                            indexed_face_count, index_version, similarity_threshold,
                            retention_hours, source_type, source_ref, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            event.id,
                            event.name,
                            event.slug,
                            event.event_date,
                            event.status.value,
                            event.photo_count,
                            event.indexed_face_count,
                            event.index_version,
                            event.similarity_threshold,
                            event.retention_hours,
                            event.source_type,
                            event.source_ref,
                            _iso(event.created_at),
                        ),
                    )
                return event
            finally:
                conn.close()

    def get_event(self, event_id: str) -> Optional[Event]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
            return self._row_to_event(row) if row else None
        finally:
            conn.close()

    def get_event_by_slug(self, slug: str) -> Optional[Event]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM events WHERE slug = ?", (slug,)).fetchone()
            return self._row_to_event(row) if row else None
        finally:
            conn.close()

    def list_events(self) -> list[Event]:
        conn = self._connect()
        try:
            rows = conn.execute("SELECT * FROM events ORDER BY created_at DESC").fetchall()
            return [self._row_to_event(r) for r in rows]
        finally:
            conn.close()

    def update_event(
        self,
        event_id: str,
        *,
        name: Optional[str] = None,
        event_date: Optional[str] = None,
        status: Optional[EventStatus] = None,
        photo_count: Optional[int] = None,
        indexed_face_count: Optional[int] = None,
        index_version: Optional[str] = None,
        similarity_threshold: Optional[float] = None,
        retention_hours: Optional[int] = None,
        source_type: Optional[str] = None,
        source_ref: Optional[str] = None,
    ) -> Optional[Event]:
        updates: list[str] = []
        params: list[Any] = []
        mapping: list[tuple[str, Any]] = [
            ("name", name),
            ("event_date", event_date),
            ("status", status.value if status is not None else None),
            ("photo_count", photo_count),
            ("indexed_face_count", indexed_face_count),
            ("index_version", index_version),
            ("similarity_threshold", similarity_threshold),
            ("retention_hours", retention_hours),
            ("source_type", source_type),
            ("source_ref", source_ref),
        ]
        for col, val in mapping:
            if val is not None:
                updates.append(f"{col} = ?")
                params.append(val)
        if not updates:
            return self.get_event(event_id)
        params.append(event_id)
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        f"UPDATE events SET {', '.join(updates)} WHERE id = ?", params
                    )
                row = conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
                return self._row_to_event(row) if row else None
            finally:
                conn.close()

    def delete_event(self, event_id: str) -> bool:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
                    return cur.rowcount > 0
            finally:
                conn.close()

    # --- Photos & Faces ---
    def upsert_photo(self, photo: Photo) -> tuple[Photo, bool]:
        with self._lock:
            conn = self._connect()
            try:
                existing = conn.execute(
                    "SELECT * FROM photos WHERE event_id = ? AND content_hash = ?",
                    (photo.event_id, photo.content_hash),
                ).fetchone()
                if existing is None and photo.drive_file_id:
                    existing = conn.execute(
                        "SELECT * FROM photos WHERE event_id = ? AND drive_file_id = ?",
                        (photo.event_id, photo.drive_file_id),
                    ).fetchone()
                if existing is not None:
                    return self._row_to_photo(existing), False
                with conn:
                    conn.execute(
                        """
                        INSERT INTO photos (
                            id, event_id, original_filename, drive_file_id,
                            r2_object_key, local_path, content_hash, width, height,
                            file_size, thumbnail_key, indexing_status, face_count,
                            error_message, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            photo.id,
                            photo.event_id,
                            photo.original_filename,
                            photo.drive_file_id,
                            photo.r2_object_key,
                            photo.local_path,
                            photo.content_hash,
                            photo.width,
                            photo.height,
                            photo.file_size,
                            photo.thumbnail_key,
                            photo.indexing_status.value,
                            photo.face_count,
                            photo.error_message,
                            _iso(photo.created_at),
                            _iso(photo.updated_at),
                        ),
                    )
                return photo, True
            finally:
                conn.close()

    def get_photo(self, photo_id: str) -> Optional[Photo]:
        conn = self._connect()
        try:
            row = conn.execute("SELECT * FROM photos WHERE id = ?", (photo_id,)).fetchone()
            return self._row_to_photo(row) if row else None
        finally:
            conn.close()

    def list_photos(
        self,
        event_id: str,
        *,
        status: Optional[IndexingStatus] = None,
        search: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Photo]:
        clauses = ["event_id = ?"]
        params: list[Any] = [event_id]
        if status is not None:
            clauses.append("indexing_status = ?")
            params.append(status.value)
        if search:
            clauses.append("(original_filename LIKE ? OR id LIKE ?)")
            like = f"%{search}%"
            params.extend([like, like])
        params.extend([limit, offset])
        conn = self._connect()
        try:
            rows = conn.execute(
                f"SELECT * FROM photos WHERE {' AND '.join(clauses)} "
                f"ORDER BY created_at DESC LIMIT ? OFFSET ?",
                params,
            ).fetchall()
            return [self._row_to_photo(r) for r in rows]
        finally:
            conn.close()

    def count_photos_by_status(self, event_id: str) -> dict[str, int]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT indexing_status, COUNT(*) AS cnt FROM photos WHERE event_id = ? GROUP BY indexing_status",
                (event_id,),
            ).fetchall()
            counts = {s.value: 0 for s in IndexingStatus}
            for row in rows:
                counts[row["indexing_status"]] = int(row["cnt"])
            counts["total"] = sum(counts.values())
            return counts
        finally:
            conn.close()

    def update_photo_indexing(
        self,
        photo_id: str,
        *,
        status: IndexingStatus,
        face_count: int = 0,
        width: Optional[int] = None,
        height: Optional[int] = None,
        file_size: Optional[int] = None,
        thumbnail_key: Optional[str] = None,
        r2_object_key: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        now = _iso(utc_now())
        with self._lock:
            conn = self._connect()
            try:
                sets = ["indexing_status = ?", "face_count = ?", "error_message = ?", "updated_at = ?"]
                params: list[Any] = [status.value, face_count, error_message, now]
                if width is not None:
                    sets.append("width = ?")
                    params.append(width)
                if height is not None:
                    sets.append("height = ?")
                    params.append(height)
                if file_size is not None:
                    sets.append("file_size = ?")
                    params.append(file_size)
                if thumbnail_key is not None:
                    sets.append("thumbnail_key = ?")
                    params.append(thumbnail_key)
                if r2_object_key is not None:
                    sets.append("r2_object_key = ?")
                    params.append(r2_object_key)
                params.append(photo_id)
                with conn:
                    conn.execute(
                        f"UPDATE photos SET {', '.join(sets)} WHERE id = ?", params
                    )
            finally:
                conn.close()

    def reset_failed_photos(self, event_id: str) -> int:
        now = _iso(utc_now())
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    cur = conn.execute(
                        "UPDATE photos SET indexing_status = 'pending', error_message = NULL, updated_at = ? "
                        "WHERE event_id = ? AND indexing_status = 'failed'",
                        (now, event_id),
                    )
                    return cur.rowcount
            finally:
                conn.close()

    def delete_photo(self, photo_id: str) -> bool:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    cur = conn.execute("DELETE FROM photos WHERE id = ?", (photo_id,))
                    return cur.rowcount > 0
            finally:
                conn.close()

    def save_faces(self, faces: list[Face]) -> None:
        if not faces:
            return
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.executemany(
                        """
                        INSERT INTO faces (
                            id, photo_id, event_id, bbox_x, bbox_y, bbox_w, bbox_h,
                            embedding_reference, detection_quality, blur_score, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        [
                            (
                                f.id,
                                f.photo_id,
                                f.event_id,
                                f.bounding_box.x,
                                f.bounding_box.y,
                                f.bounding_box.width,
                                f.bounding_box.height,
                                f.embedding_reference,
                                f.detection_quality,
                                f.blur_score,
                                _iso(f.created_at),
                            )
                            for f in faces
                        ],
                    )
            finally:
                conn.close()

    def get_faces_for_photo(self, photo_id: str) -> list[Face]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM faces WHERE photo_id = ?", (photo_id,)
            ).fetchall()
            return [self._row_to_face(r) for r in rows]
        finally:
            conn.close()

    def get_photo_id_by_embedding_ref(
        self, event_id: str, embedding_reference: int
    ) -> Optional[str]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT photo_id FROM faces WHERE event_id = ? AND embedding_reference = ? LIMIT 1",
                (event_id, embedding_reference),
            ).fetchone()
            return str(row["photo_id"]) if row else None
        finally:
            conn.close()

    def get_max_embedding_ref(self, event_id: str) -> int:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT COALESCE(MAX(embedding_reference), 0) AS max_ref FROM faces WHERE event_id = ?",
                (event_id,),
            ).fetchone()
            return int(row["max_ref"]) if row else 0
        finally:
            conn.close()

    # --- Indexing runs ---
    def create_indexing_run(
        self, event_id: str, total_discovered: int, model_version: str
    ) -> str:
        run_id = new_id("run")
        now = _iso(utc_now())
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO indexing_runs (
                            id, event_id, status, total_discovered, model_version,
                            started_at, updated_at
                        ) VALUES (?, ?, 'running', ?, ?, ?, ?)
                        """,
                        (run_id, event_id, total_discovered, model_version, now, now),
                    )
                return run_id
            finally:
                conn.close()

    def update_indexing_run(
        self,
        run_id: str,
        *,
        status: Optional[str] = None,
        processed_count: Optional[int] = None,
        indexed_faces_count: Optional[int] = None,
        skipped_count: Optional[int] = None,
        failed_count: Optional[int] = None,
        current_batch: Optional[int] = None,
        images_per_sec: Optional[float] = None,
        completed: bool = False,
    ) -> None:
        now = _iso(utc_now())
        sets = ["updated_at = ?"]
        params: list[Any] = [now]
        for col, val in (
            ("status", status),
            ("processed_count", processed_count),
            ("indexed_faces_count", indexed_faces_count),
            ("skipped_count", skipped_count),
            ("failed_count", failed_count),
            ("current_batch", current_batch),
            ("images_per_sec", images_per_sec),
        ):
            if val is not None:
                sets.append(f"{col} = ?")
                params.append(val)
        if completed:
            sets.append("completed_at = ?")
            params.append(now)
        params.append(run_id)
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        f"UPDATE indexing_runs SET {', '.join(sets)} WHERE id = ?", params
                    )
            finally:
                conn.close()

    def get_latest_indexing_run(self, event_id: str) -> Optional[dict[str, Any]]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM indexing_runs WHERE event_id = ? ORDER BY started_at DESC LIMIT 1",
                (event_id,),
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    # --- Guest Sessions & Search Jobs ---
    def create_guest_session(self, session: GuestSession) -> GuestSession:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO guest_sessions (
                            id, event_id, consent_timestamp, consent_ip_hash, expires_at, created_at
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            session.id,
                            session.event_id,
                            _iso(session.consent_timestamp),
                            session.consent_ip_hash,
                            _iso(session.expires_at),
                            _iso(session.created_at),
                        ),
                    )
                return session
            finally:
                conn.close()

    def get_guest_session(self, session_id: str) -> Optional[GuestSession]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM guest_sessions WHERE id = ?", (session_id,)
            ).fetchone()
            if not row:
                return None
            return GuestSession(
                id=row["id"],
                event_id=row["event_id"],
                consent_timestamp=_parse_dt(row["consent_timestamp"]) or utc_now(),
                consent_ip_hash=row["consent_ip_hash"],
                expires_at=_parse_dt(row["expires_at"]) or utc_now(),
                created_at=_parse_dt(row["created_at"]) or utc_now(),
            )
        finally:
            conn.close()

    def create_or_get_search_job(self, job: SearchJob) -> tuple[SearchJob, bool]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM search_jobs WHERE session_id = ? AND idempotency_key = ?",
                    (job.session_id, job.idempotency_key),
                ).fetchone()
                if row:
                    return self._row_to_search_job(row), False
                with conn:
                    conn.execute(
                        """
                        INSERT INTO search_jobs (
                            id, session_id, event_id, status, idempotency_key,
                            submitted_at, started_at, completed_at, error_message, match_count
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            job.id,
                            job.session_id,
                            job.event_id,
                            job.status.value,
                            job.idempotency_key,
                            _iso(job.submitted_at),
                            _iso(job.started_at),
                            _iso(job.completed_at),
                            job.error_message,
                            job.match_count,
                        ),
                    )
                return job, True
            finally:
                conn.close()

    @staticmethod
    def _row_to_search_job(row: sqlite3.Row) -> SearchJob:
        return SearchJob(
            id=row["id"],
            session_id=row["session_id"],
            event_id=row["event_id"],
            status=SearchJobStatus(row["status"]),
            idempotency_key=row["idempotency_key"],
            submitted_at=_parse_dt(row["submitted_at"]) or utc_now(),
            started_at=_parse_dt(row["started_at"]),
            completed_at=_parse_dt(row["completed_at"]),
            error_message=row["error_message"],
            match_count=row["match_count"],
        )

    def get_search_job(self, job_id: str) -> Optional[SearchJob]:
        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT * FROM search_jobs WHERE id = ?", (job_id,)
            ).fetchone()
            return self._row_to_search_job(row) if row else None
        finally:
            conn.close()

    def update_search_job(
        self,
        job_id: str,
        *,
        status: SearchJobStatus,
        match_count: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        now = _iso(utc_now())
        sets = ["status = ?", "error_message = ?"]
        params: list[Any] = [status.value, error_message]
        if status == SearchJobStatus.PROCESSING:
            sets.append("started_at = COALESCE(started_at, ?)")
            params.append(now)
        elif status in (SearchJobStatus.COMPLETED, SearchJobStatus.FAILED):
            sets.append("completed_at = ?")
            params.append(now)
        if match_count is not None:
            sets.append("match_count = ?")
            params.append(match_count)
        params.append(job_id)
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        f"UPDATE search_jobs SET {', '.join(sets)} WHERE id = ?", params
                    )
            finally:
                conn.close()

    def save_search_results(self, job_id: str, results: list[SearchResult]) -> None:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        "DELETE FROM search_results WHERE search_job_id = ?", (job_id,)
                    )
                    conn.executemany(
                        "INSERT INTO search_results (id, search_job_id, photo_id, similarity_score) "
                        "VALUES (?, ?, ?, ?)",
                        [(r.id, r.search_job_id, r.photo_id, r.similarity_score) for r in results],
                    )
            finally:
                conn.close()

    def get_search_results_with_photos(
        self, job_id: str, *, limit: int = 200, offset: int = 0
    ) -> list[tuple[SearchResult, Photo]]:
        conn = self._connect()
        try:
            rows = conn.execute(
                """
                SELECT r.id AS res_id, r.search_job_id, r.photo_id, r.similarity_score,
                       p.*
                FROM search_results r
                JOIN photos p ON p.id = r.photo_id
                WHERE r.search_job_id = ?
                ORDER BY r.similarity_score DESC
                LIMIT ? OFFSET ?
                """,
                (job_id, limit, offset),
            ).fetchall()
            out: list[tuple[SearchResult, Photo]] = []
            for row in rows:
                res = SearchResult(
                    id=row["res_id"],
                    search_job_id=row["search_job_id"],
                    photo_id=row["photo_id"],
                    similarity_score=float(row["similarity_score"]),
                )
                photo = self._row_to_photo(row)
                out.append((res, photo))
            return out
        finally:
            conn.close()

    def session_owns_photo(self, session_id: str, photo_id: str) -> bool:
        conn = self._connect()
        try:
            row = conn.execute(
                """
                SELECT 1
                FROM search_results r
                JOIN search_jobs j ON j.id = r.search_job_id
                WHERE j.session_id = ? AND r.photo_id = ?
                LIMIT 1
                """,
                (session_id, photo_id),
            ).fetchone()
            return row is not None
        finally:
            conn.close()

    # --- Index Versions ---
    def save_index_version(self, idx: IndexVersion) -> IndexVersion:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO index_versions (
                            id, event_id, version, artifact_location, checksum,
                            model_version, face_count, created_at, status
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(event_id, version) DO UPDATE SET
                            artifact_location = excluded.artifact_location,
                            checksum = excluded.checksum,
                            model_version = excluded.model_version,
                            face_count = excluded.face_count,
                            status = excluded.status
                        """,
                        (
                            idx.id,
                            idx.event_id,
                            idx.version,
                            idx.artifact_location,
                            idx.checksum,
                            idx.model_version,
                            idx.face_count,
                            _iso(idx.created_at),
                            idx.status.value,
                        ),
                    )
                return idx
            finally:
                conn.close()

    def list_index_versions(self, event_id: str) -> list[IndexVersion]:
        conn = self._connect()
        try:
            rows = conn.execute(
                "SELECT * FROM index_versions WHERE event_id = ? ORDER BY created_at DESC",
                (event_id,),
            ).fetchall()
            return [
                IndexVersion(
                    id=r["id"],
                    event_id=r["event_id"],
                    version=r["version"],
                    artifact_location=r["artifact_location"],
                    checksum=r["checksum"],
                    model_version=r["model_version"],
                    face_count=r["face_count"],
                    created_at=_parse_dt(r["created_at"]) or utc_now(),
                    status=IndexVersionStatus(r["status"]),
                )
                for r in rows
            ]
        finally:
            conn.close()

    def activate_index_version(self, event_id: str, version: str) -> Optional[IndexVersion]:
        with self._lock:
            conn = self._connect()
            try:
                row = conn.execute(
                    "SELECT * FROM index_versions WHERE event_id = ? AND version = ?",
                    (event_id, version),
                ).fetchone()
                if not row:
                    return None
                with conn:
                    conn.execute(
                        "UPDATE index_versions SET status = 'archived' WHERE event_id = ? AND status = 'active'",
                        (event_id,),
                    )
                    conn.execute(
                        "UPDATE index_versions SET status = 'active' WHERE event_id = ? AND version = ?",
                        (event_id, version),
                    )
                    conn.execute(
                        "UPDATE events SET index_version = ?, status = 'ready' WHERE id = ?",
                        (version, event_id),
                    )
                updated = conn.execute(
                    "SELECT * FROM index_versions WHERE event_id = ? AND version = ?",
                    (event_id, version),
                ).fetchone()
                return IndexVersion(
                    id=updated["id"],
                    event_id=updated["event_id"],
                    version=updated["version"],
                    artifact_location=updated["artifact_location"],
                    checksum=updated["checksum"],
                    model_version=updated["model_version"],
                    face_count=updated["face_count"],
                    created_at=_parse_dt(updated["created_at"]) or utc_now(),
                    status=IndexVersionStatus(updated["status"]),
                )
            finally:
                conn.close()

    # --- Download Jobs ---
    def create_download_job(self, job: DownloadJob) -> DownloadJob:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        """
                        INSERT INTO download_jobs (
                            id, session_id, event_id, photo_ids_json, status,
                            zip_object_key, file_size, expires_at, error_message,
                            created_at, completed_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            job.id,
                            job.session_id,
                            job.event_id,
                            json.dumps(job.photo_ids),
                            job.status.value,
                            job.zip_object_key,
                            job.file_size,
                            _iso(job.expires_at),
                            job.error_message,
                            _iso(job.created_at),
                            _iso(job.completed_at),
                        ),
                    )
                return job
            finally:
                conn.close()

    def get_download_job(self, job_id: str) -> Optional[DownloadJob]:
        conn = self._connect()
        try:
            r = conn.execute("SELECT * FROM download_jobs WHERE id = ?", (job_id,)).fetchone()
            if not r:
                return None
            return DownloadJob(
                id=r["id"],
                session_id=r["session_id"],
                event_id=r["event_id"],
                photo_ids=json.loads(r["photo_ids_json"]),
                status=DownloadJobStatus(r["status"]),
                zip_object_key=r["zip_object_key"],
                file_size=r["file_size"],
                expires_at=_parse_dt(r["expires_at"]),
                error_message=r["error_message"],
                created_at=_parse_dt(r["created_at"]) or utc_now(),
                completed_at=_parse_dt(r["completed_at"]),
            )
        finally:
            conn.close()

    def update_download_job(
        self,
        job_id: str,
        *,
        status: str,
        zip_object_key: Optional[str] = None,
        file_size: Optional[int] = None,
        expires_at: Optional[str] = None,
        error_message: Optional[str] = None,
    ) -> None:
        now = _iso(utc_now())
        sets = ["status = ?", "error_message = ?"]
        params: list[Any] = [status, error_message]
        if zip_object_key is not None:
            sets.append("zip_object_key = ?")
            params.append(zip_object_key)
        if file_size is not None:
            sets.append("file_size = ?")
            params.append(file_size)
        if expires_at is not None:
            sets.append("expires_at = ?")
            params.append(expires_at)
        if status in (DownloadJobStatus.READY.value, DownloadJobStatus.FAILED.value):
            sets.append("completed_at = ?")
            params.append(now)
        params.append(job_id)
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        f"UPDATE download_jobs SET {', '.join(sets)} WHERE id = ?", params
                    )
            finally:
                conn.close()

    def record_download_event(
        self, session_id: str, event_id: str, photo_id: Optional[str], download_type: str
    ) -> None:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        "INSERT INTO download_events (id, session_id, event_id, photo_id, download_type, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (new_id("dl"), session_id, event_id, photo_id, download_type, _iso(utc_now())),
                    )
            finally:
                conn.close()

    # --- Audit & Admin Telemetry ---
    def append_audit_log(self, entry: AuditLogEntry) -> None:
        with self._lock:
            conn = self._connect()
            try:
                with conn:
                    conn.execute(
                        "INSERT INTO audit_logs (id, actor_type, actor_id, event_id, action, details_json, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            entry.id,
                            entry.actor_type,
                            entry.actor_id,
                            entry.event_id,
                            entry.action,
                            entry.details_json,
                            _iso(entry.created_at),
                        ),
                    )
            finally:
                conn.close()

    def list_audit_logs(
        self, event_id: Optional[str] = None, limit: int = 50
    ) -> list[AuditLogEntry]:
        conn = self._connect()
        try:
            if event_id:
                rows = conn.execute(
                    "SELECT * FROM audit_logs WHERE event_id = ? ORDER BY created_at DESC LIMIT ?",
                    (event_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [
                AuditLogEntry(
                    id=r["id"],
                    actor_type=r["actor_type"],
                    actor_id=r["actor_id"],
                    event_id=r["event_id"],
                    action=r["action"],
                    details_json=r["details_json"],
                    created_at=_parse_dt(r["created_at"]) or utc_now(),
                )
                for r in rows
            ]
        finally:
            conn.close()

    def get_admin_analytics(self, event_id: Optional[str] = None) -> dict[str, Any]:
        conn = self._connect()
        try:
            where = "WHERE event_id = ?" if event_id else ""
            params: tuple[Any, ...] = (event_id,) if event_id else ()

            photo_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_photos,
                    SUM(CASE WHEN indexing_status = 'indexed' THEN 1 ELSE 0 END) AS indexed_photos,
                    SUM(CASE WHEN indexing_status = 'failed' THEN 1 ELSE 0 END) AS failed_photos,
                    SUM(CASE WHEN indexing_status = 'skipped' THEN 1 ELSE 0 END) AS skipped_photos,
                    COALESCE(SUM(file_size), 0) AS total_bytes
                FROM photos {where}
                """,
                params,
            ).fetchone()

            face_count = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM faces {where}", params
            ).fetchone()["cnt"]

            sessions_count = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM guest_sessions {where}", params
            ).fetchone()["cnt"]

            search_stats = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS total_searches,
                    SUM(CASE WHEN status = 'completed' AND match_count > 0 THEN 1 ELSE 0 END) AS successful_matches,
                    SUM(CASE WHEN status = 'completed' AND match_count = 0 THEN 1 ELSE 0 END) AS no_match_searches,
                    SUM(CASE WHEN status IN ('queued', 'processing') THEN 1 ELSE 0 END) AS queue_backlog,
                    AVG(CASE WHEN started_at IS NOT NULL AND completed_at IS NOT NULL
                        THEN (julianday(completed_at) - julianday(started_at)) * 86400000.0
                        END) AS avg_latency_ms
                FROM search_jobs {where}
                """,
                params,
            ).fetchone()

            downloads_count = conn.execute(
                f"SELECT COUNT(*) AS cnt FROM download_events {where}", params
            ).fetchone()["cnt"]

            # Hourly/recent search buckets for charts
            recent_searches = conn.execute(
                f"""
                SELECT substr(submitted_at, 1, 13) AS hour_bucket,
                       COUNT(*) AS searches,
                       SUM(CASE WHEN match_count > 0 THEN 1 ELSE 0 END) AS matches
                FROM search_jobs {where}
                GROUP BY hour_bucket
                ORDER BY hour_bucket DESC
                LIMIT 24
                """,
                params,
            ).fetchall()

            return {
                "total_photos": int(photo_row["total_photos"] or 0),
                "indexed_photos": int(photo_row["indexed_photos"] or 0),
                "failed_photos": int(photo_row["failed_photos"] or 0),
                "skipped_photos": int(photo_row["skipped_photos"] or 0),
                "storage_bytes": int(photo_row["total_bytes"] or 0),
                "indexed_faces": int(face_count or 0),
                "guest_sessions": int(sessions_count or 0),
                "total_searches": int(search_stats["total_searches"] or 0),
                "successful_matches": int(search_stats["successful_matches"] or 0),
                "no_match_searches": int(search_stats["no_match_searches"] or 0),
                "queue_backlog": int(search_stats["queue_backlog"] or 0),
                "avg_search_latency_ms": round(float(search_stats["avg_latency_ms"] or 0.0), 2),
                "total_downloads": int(downloads_count or 0),
                "search_timeline": [
                    {
                        "bucket": r["hour_bucket"],
                        "searches": int(r["searches"]),
                        "matches": int(r["matches"] or 0),
                    }
                    for r in reversed(recent_searches)
                ],
            }
        finally:
            conn.close()
