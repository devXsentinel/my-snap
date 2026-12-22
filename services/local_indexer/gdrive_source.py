"""Authorized Google Drive OAuth2 folder browser and resumable batch downloader."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from services.local_indexer.local_source import SourcePhoto
from services.local_indexer.thumbnails import SUPPORTED_IMAGE_EXTENSIONS

SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]


@dataclass(slots=True)
class DriveFolder:
    id: str
    name: str


@dataclass(slots=True)
class DriveFileMeta:
    id: str
    name: str
    size: int
    mime_type: str


class GoogleDriveSource:
    """Connects to an authorized Google Drive account to browse and download event folders."""

    def __init__(
        self,
        *,
        client_secrets_path: Path,
        token_path: Path,
        download_cache_dir: Path,
    ) -> None:
        self.client_secrets_path = Path(client_secrets_path)
        self.token_path = Path(token_path)
        self.download_cache_dir = Path(download_cache_dir)
        self.download_cache_dir.mkdir(parents=True, exist_ok=True)
        self._service = None

    def authenticate(self):
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build

        creds: Optional[Credentials] = None
        if self.token_path.is_file():
            creds = Credentials.from_authorized_user_file(str(self.token_path), SCOPES)
        if not creds or not creds.valid:
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
            else:
                if not self.client_secrets_path.is_file():
                    raise FileNotFoundError(
                        f"Google OAuth client secrets file not found at {self.client_secrets_path}. "
                        "Place your OAuth Desktop client JSON there or use Local Folder import."
                    )
                flow = InstalledAppFlow.from_client_secrets_file(
                    str(self.client_secrets_path), SCOPES
                )
                creds = flow.run_local_server(port=0)
            self.token_path.parent.mkdir(parents=True, exist_ok=True)
            self.token_path.write_text(creds.to_json(), encoding="utf-8")

        self._service = build("drive", "v3", credentials=creds, cache_discovery=False)
        return self._service

    def _svc(self):
        return self._service or self.authenticate()

    def list_folders(self, parent_id: str = "root", limit: int = 100) -> list[DriveFolder]:
        svc = self._svc()
        query = (
            f"'{parent_id}' in parents and "
            "mimeType = 'application/vnd.google-apps.folder' and trashed = false"
        )
        resp = (
            svc.files()
            .list(q=query, pageSize=limit, fields="files(id, name)", orderBy="name")
            .execute()
        )
        return [DriveFolder(id=f["id"], name=f["name"]) for f in resp.get("files", [])]

    def list_folder_images(self, folder_id: str) -> Iterator[DriveFileMeta]:
        svc = self._svc()
        page_token: Optional[str] = None
        query = f"'{folder_id}' in parents and trashed = false and mimeType contains 'image/'"
        while True:
            resp = (
                svc.files()
                .list(
                    q=query,
                    pageSize=500,
                    pageToken=page_token,
                    fields="nextPageToken, files(id, name, size, mimeType)",
                )
                .execute()
            )
            for f in resp.get("files", []):
                ext = Path(f["name"]).suffix.lower()
                if ext in SUPPORTED_IMAGE_EXTENSIONS or f.get("mimeType", "").startswith("image/"):
                    yield DriveFileMeta(
                        id=f["id"],
                        name=f["name"],
                        size=int(f.get("size", 0) or 0),
                        mime_type=f.get("mimeType", "image/jpeg"),
                    )
            page_token = resp.get("nextPageToken")
            if not page_token:
                break

    def download_image_resumable(self, event_id: str, meta: DriveFileMeta) -> SourcePhoto:
        from googleapiclient.http import MediaIoBaseDownload

        event_dir = self.download_cache_dir / event_id
        event_dir.mkdir(parents=True, exist_ok=True)
        safe_name = Path(meta.name).name
        dest = event_dir / f"{meta.id}_{safe_name}"
        if dest.is_file() and meta.size > 0 and dest.stat().st_size == meta.size:
            return SourcePhoto(
                filename=safe_name,
                local_path=dest,
                file_size=meta.size,
                drive_file_id=meta.id,
            )

        svc = self._svc()
        part = dest.with_suffix(dest.suffix + ".part")
        request = svc.files().get_media(fileId=meta.id)
        with part.open("wb") as fh:
            downloader = MediaIoBaseDownload(fh, request, chunksize=4 * 1024 * 1024)
            done = False
            while not done:
                _, done = downloader.next_chunk()
        part.replace(dest)
        return SourcePhoto(
            filename=safe_name,
            local_path=dest,
            file_size=dest.stat().st_size,
            drive_file_id=meta.id,
        )

    def iter_downloaded_batches(
        self, event_id: str, folder_id: str, batch_size: int = 32
    ) -> Iterator[list[SourcePhoto]]:
        batch: list[SourcePhoto] = []
        for meta in self.list_folder_images(folder_id):
            batch.append(self.download_image_resumable(event_id, meta))
            if len(batch) >= batch_size:
                yield batch
                batch = []
        if batch:
            yield batch
