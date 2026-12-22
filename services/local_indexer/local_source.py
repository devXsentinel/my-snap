"""Local directory photo discovery source (streaming generator)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from services.local_indexer.thumbnails import SUPPORTED_IMAGE_EXTENSIONS


@dataclass(slots=True)
class SourcePhoto:
    """Represents a discovered source image prior to ingestion."""

    filename: str
    local_path: Path
    file_size: int
    drive_file_id: Optional[str] = None


class LocalFolderSource:
    """Lazily scans a local directory for supported event photographs."""

    def __init__(self, root_dir: Path | str) -> None:
        self.root_dir = Path(root_dir).resolve()
        if not self.root_dir.is_dir():
            raise FileNotFoundError(f"Local source folder does not exist: {self.root_dir}")

    def iter_photos(self) -> Iterator[SourcePhoto]:
        for path in sorted(self.root_dir.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() not in SUPPORTED_IMAGE_EXTENSIONS:
                continue
            yield SourcePhoto(
                filename=path.name,
                local_path=path,
                file_size=path.stat().st_size,
                drive_file_id=None,
            )

    def count_photos(self) -> int:
        return sum(
            1
            for p in self.root_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        )
