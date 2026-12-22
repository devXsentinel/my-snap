"""Download and verify commercially permitted ONNX models (YuNet, AuraFace-v1, SFace)."""

from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from packages.eventsnap_core.config import get_settings
from packages.eventsnap_core.recognition.factory import MODEL_SPECS, ensure_model_downloaded, sha256_file


def main() -> None:
    cfg = get_settings()
    for key in ("yunet", "sface", "aurafaces"):
        spec = MODEL_SPECS[key]
        print(f"[{key}] Downloading {spec['filename']} (License: {spec['license']})...")
        path = ensure_model_downloaded(key, cfg.models_dir)  # type: ignore[arg-type]
        digest = sha256_file(path)
        size_mb = path.stat().st_size / (1024 * 1024)
        print(f"  -> Saved to {path} ({size_mb:.2f} MB, sha256={digest[:16]}...)")


if __name__ == "__main__":
    main()
