# Windows 11 Installation Guide — MY SNAP Local Indexer

## Hardware Target
- **CPU:** Intel Core i7-13650HX (or modern x64 multi-core CPU)
- **RAM:** 16 GB+
- **GPU:** NVIDIA GeForce RTX (e.g. RTX 4050 6 GB VRAM) — falls back cleanly to CPU if CUDA 13 runtime DLLs are absent
- **Storage:** 512 GB SSD

## 1. Prerequisites
1. Install **Python 3.12 (64-bit)** from python.org (check *"Add Python to PATH"*).
2. Install **Node.js 22+ LTS** (only needed if running the Next.js web UI locally).
3. *(Optional for RTX GPU acceleration)* `pyproject.toml` pins `onnxruntime-gpu` `<1.27.0` (CUDA 12.x + cuDNN 9.x). Ensure CUDA 12 + cuDNN 9 DLLs are installed via NVIDIA CUDA Toolkit or PyTorch CUDA 12 (`torch/lib` / `nvidia-cudnn-cu12`). `AuraFaceEmbedder` discovers `torch/lib` and `nvidia/*/bin` automatically on Windows.

## 2. Setup Environment
```powershell
cd "d:\github projects\pic finder"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env
```

## 3. Download Commercially Permitted Face Models
```powershell
python scripts/download_models.py
```
This downloads:
- `face_detection_yunet_2023mar.onnx` (MIT)
- `face_recognition_sface_2021dec.onnx` (Apache-2.0)
- `glintr100.onnx` (`fal/AuraFace-v1`, Apache-2.0)

## 4. Google Drive OAuth (Optional)
1. In Google Cloud Console, enable the **Google Drive API**.
2. Create an **OAuth 2.0 Client ID (Desktop App)** and save the JSON as `./secrets/google_oauth_client.json`.
3. On first Drive run, a browser window opens for read-only Drive authorization and caches `./secrets/google_token.json`.
