# Local Indexing & Calibration Guide

## Workflow Overview
`Select/Create Event → Scan Images → Validate & Generate Thumbnails → Detect & Embed Faces → Build FAISS Index → Calibrate Threshold → Sync to Cloud → Mark Ready`

## 1. Launch the Native Windows 11 Desktop App
```powershell
.\.venv\Scripts\python.exe -m services.local_indexer.cli launch-gui
```
Or run headless via CLI:

```powershell
# 1. Create an event
.\.venv\Scripts\python.exe -m services.local_indexer.cli create-event --name "Annual Gala" --slug "annual-gala-2026" --event-date "2026-12-23"

# 2. Index a local folder (supports pause/resume via SQLite manifest)
.\.venv\Scripts\python.exe -m services.local_indexer.cli index-local --event-id annual-gala-2026 --folder "D:\Events\GalaOriginals"

# Or index directly from a Google Drive folder link/ID (with recursive subfolders & optional cache cleanup)
.\.venv\Scripts\python.exe -m services.local_indexer.cli index-gdrive --event-id annual-gala-2026 --folder "https://drive.google.com/drive/folders/<DRIVE_FOLDER_ID>?usp=sharing" --cleanup-cache

# 3. Retry any corrupted/failed images
.\.venv\Scripts\python.exe -m services.local_indexer.cli retry-failed --event-id annual-gala-2026
```

## 2. Calibrate Similarity Threshold (Recommended Before Event)
Prepare a small labelled folder `<samples>/<person_name>/*.jpg` (3–5 photos per person across ~10 people) and run:
```powershell
.\.venv\Scripts\python.exe -m services.local_indexer.cli calibrate --samples-dir ".\calibration_samples" --output-json ".\calibration_report.json"
```
This computes FAR, FRR, EER, and recommends the optimal cosine similarity threshold for your event's lighting conditions.

## 3. Sync to Cloudflare R2 & Publish
Configure `EVENTSNAP_STORAGE_BACKEND=r2` and `EVENTSNAP_R2_*` in `.env`, then run:
```powershell
.\.venv\Scripts\python.exe -m services.local_indexer.cli sync-cloud --event-id annual-gala-2026 --remote-api-url "https://api.eventsnap.example.com" --admin-token "<JWT>"
```
