"""Image validation, EXIF-aware loading, hashing, and WebP thumbnail generation."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

SUPPORTED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}


def compute_file_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 checksum streaming in chunks without loading whole file into RAM."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def validate_and_decode_image(path: Path) -> tuple[np.ndarray, int, int]:
    """Validate an image file for corruption, honor EXIF orientation, and return BGR array."""
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"Missing or empty image file: {path}")

    try:
        with Image.open(path) as img:
            img.verify()
        with Image.open(path) as img:
            img = ImageOps.exif_transpose(img)
            if img.mode != "RGB":
                img = img.convert("RGB")
            width, height = img.size
            if width < 16 or height < 16:
                raise ValueError(f"Image dimensions too small: {width}x{height}")
            rgb = np.asarray(img, dtype=np.uint8)
            bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
            return bgr, width, height
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValueError(f"Corrupted or unsupported image {path.name}: {exc}") from exc


def generate_webp_thumbnail(
    image_bgr: np.ndarray,
    *,
    max_size: int = 720,
    quality: int = 82,
) -> bytes:
    """Create a web-optimized WebP thumbnail while preserving aspect ratio."""
    h, w = image_bgr.shape[:2]
    scale = min(1.0, float(max_size) / float(max(h, w)))
    if scale < 1.0:
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        resized = cv2.resize(image_bgr, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        resized = image_bgr

    rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB)
    pil_img = Image.fromarray(rgb)
    buf = io.BytesIO()
    pil_img.save(buf, format="WEBP", quality=quality, method=4)
    return buf.getvalue()
