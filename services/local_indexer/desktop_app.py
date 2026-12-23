"""Windows 11 Local Indexing Desktop Application (CustomTkinter)."""

from __future__ import annotations

import threading
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import Optional

import customtkinter as ctk

from packages.eventsnap_core.config import get_settings
from packages.eventsnap_core.db.models import Event
from packages.eventsnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.eventsnap_core.recognition.factory import create_recognition_service
from packages.eventsnap_core.storage.r2_client import create_object_store
from services.local_indexer.cloud_sync import CloudSyncService
from services.local_indexer.gdrive_source import GoogleDriveSource, extract_drive_folder_id
from services.local_indexer.local_source import LocalFolderSource
from services.local_indexer.pipeline import IndexingProgress, LocalIndexingPipeline


class EventSnapDesktopApp(ctk.CTk):
    """Native dark-mode Windows 11 workstation app for bulk event photo indexing."""

    def __init__(self) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title("MY SNAP — Local RTX Workstation Indexer")
        self.geometry("1040x700")
        self.minsize(920, 620)
        self.configure(fg_color="#0A0B0F")

        self.cfg = get_settings()
        self.db = SQLiteMetadataStore(self.cfg.sqlite_path)
        self.storage = create_object_store(self.cfg)
        self.recognition = None
        self.pipeline: Optional[LocalIndexingPipeline] = None
        self.selected_folder: Optional[Path] = None
        self.selected_event_id: Optional[str] = None
        self._worker_thread: Optional[threading.Thread] = None

        self._build_ui()
        self._refresh_events()

    def _build_ui(self) -> None:
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Sidebar
        sidebar = ctk.CTkFrame(self, width=280, fg_color="#11131A", corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar,
            text="MY SNAP",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="#FAFAFA",
        ).pack(anchor="w", padx=20, pady=(24, 2))
        ctk.CTkLabel(
            sidebar,
            text="Local RTX Bulk Indexer",
            font=ctk.CTkFont(size=12),
            text_color="#818CF8",
        ).pack(anchor="w", padx=20, pady=(0, 20))

        # New Event form
        ctk.CTkLabel(sidebar, text="CREATE EVENT", font=ctk.CTkFont(size=11, weight="bold"), text_color="#64748B").pack(anchor="w", padx=20, pady=(6, 4))
        self.evt_name = ctk.CTkEntry(sidebar, placeholder_text="Event Name (e.g. Gala 2026)", fg_color="#181B24", border_color="#2D3343")
        self.evt_name.pack(fill="x", padx=20, pady=4)
        self.evt_slug = ctk.CTkEntry(sidebar, placeholder_text="Slug (e.g. gala-2026)", fg_color="#181B24", border_color="#2D3343")
        self.evt_slug.pack(fill="x", padx=20, pady=4)
        self.evt_date = ctk.CTkEntry(sidebar, placeholder_text="Date (YYYY-MM-DD)", fg_color="#181B24", border_color="#2D3343")
        self.evt_date.insert(0, "2026-12-23")
        self.evt_date.pack(fill="x", padx=20, pady=4)
        ctk.CTkButton(
            sidebar,
            text="+ Create Event",
            fg_color="#6366F1",
            hover_color="#4F46E5",
            command=self._on_create_event,
        ).pack(fill="x", padx=20, pady=(6, 18))

        ctk.CTkLabel(sidebar, text="SELECT EVENT", font=ctk.CTkFont(size=11, weight="bold"), text_color="#64748B").pack(anchor="w", padx=20, pady=(6, 4))
        self.event_menu = ctk.CTkOptionMenu(
            sidebar,
            values=["No events"],
            fg_color="#181B24",
            button_color="#272C3A",
            command=self._on_select_event,
        )
        self.event_menu.pack(fill="x", padx=20, pady=4)

        # Main workspace
        main = ctk.CTkFrame(self, fg_color="#0A0B0F")
        main.grid(row=0, column=1, sticky="nsew", padx=24, pady=24)
        main.grid_columnconfigure(0, weight=1)

        # Step 1: Source
        src_card = ctk.CTkFrame(main, fg_color="#11131A", border_width=1, border_color="#1F2433", corner_radius=12)
        src_card.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        ctk.CTkLabel(src_card, text="1. Photo Source & Google Drive", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=18, pady=(14, 8))

        btn_row = ctk.CTkFrame(src_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=18, pady=(0, 8))
        ctk.CTkButton(btn_row, text="Browse Local Folder", fg_color="#1F2433", hover_color="#2C3347", command=self._choose_folder).pack(side="left", padx=(0, 10))
        ctk.CTkButton(btn_row, text="Connect Google Drive", fg_color="#1F2433", hover_color="#2C3347", command=self._connect_gdrive).pack(side="left", padx=(0, 10))
        self.folder_label = ctk.CTkLabel(btn_row, text="No folder selected", text_color="#94A3B8")
        self.folder_label.pack(side="left", padx=8)

        drive_row = ctk.CTkFrame(src_card, fg_color="transparent")
        drive_row.pack(fill="x", padx=18, pady=(0, 14))
        self.drive_entry = ctk.CTkEntry(
            drive_row,
            placeholder_text="Or paste Google Drive folder link / ID (https://drive.google.com/drive/folders/...)",
            fg_color="#181B24",
            border_color="#2D3343",
        )
        self.drive_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.cleanup_var = ctk.BooleanVar(value=True)
        self.cleanup_chk = ctk.CTkCheckBox(
            drive_row,
            text="Stream to R2 & clean Drive cache",
            variable=self.cleanup_var,
            checkbox_width=18,
            checkbox_height=18,
        )
        self.cleanup_chk.pack(side="right")

        # Step 2: Controls
        ctrl_card = ctk.CTkFrame(main, fg_color="#11131A", border_width=1, border_color="#1F2433", corner_radius=12)
        ctrl_card.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        ctk.CTkLabel(ctrl_card, text="2. Indexing & Cloud Sync Controls", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=18, pady=(14, 8))

        act_row = ctk.CTkFrame(ctrl_card, fg_color="transparent")
        act_row.pack(fill="x", padx=18, pady=(0, 14))
        self.start_btn = ctk.CTkButton(act_row, text="Start Indexing", fg_color="#6366F1", hover_color="#4F46E5", command=self._start_indexing)
        self.start_btn.pack(side="left", padx=(0, 8))
        self.pause_btn = ctk.CTkButton(act_row, text="Pause", fg_color="#272C3A", command=self._toggle_pause, state="disabled")
        self.pause_btn.pack(side="left", padx=(0, 8))
        self.cancel_btn = ctk.CTkButton(act_row, text="Cancel", fg_color="#7F1D1D", hover_color="#991B1B", command=self._cancel_indexing, state="disabled")
        self.cancel_btn.pack(side="left", padx=(0, 8))
        self.sync_btn = ctk.CTkButton(act_row, text="Sync Cloud & Mark Ready", fg_color="#059669", hover_color="#047857", command=self._sync_cloud)
        self.sync_btn.pack(side="right")

        # Step 3: Live Progress
        prog_card = ctk.CTkFrame(main, fg_color="#11131A", border_width=1, border_color="#1F2433", corner_radius=12)
        prog_card.grid(row=2, column=0, sticky="ew", pady=(0, 14))
        ctk.CTkLabel(prog_card, text="3. Live Hardware & Pipeline Telemetry", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=18, pady=(14, 8))

        self.progress_bar = ctk.CTkProgressBar(prog_card, progress_color="#818CF8", fg_color="#1F2433")
        self.progress_bar.set(0.0)
        self.progress_bar.pack(fill="x", padx=18, pady=(0, 10))

        self.stats_label = ctk.CTkLabel(
            prog_card,
            text="Status: Idle | Processed: 0/0 | Faces: 0 | Speed: 0.0 img/s | GPU: N/A",
            font=ctk.CTkFont(family="Consolas", size=12),
            text_color="#CBD5E1",
        )
        self.stats_label.pack(anchor="w", padx=18, pady=(0, 14))

        # Log console
        self.log_box = ctk.CTkTextbox(main, fg_color="#0E1016", border_width=1, border_color="#1F2433", text_color="#94A3B8", font=ctk.CTkFont(family="Consolas", size=12))
        self.log_box.grid(row=3, column=0, sticky="nsew")
        main.grid_rowconfigure(3, weight=1)

    def _log(self, msg: str) -> None:
        self.after(0, lambda: (self.log_box.insert("end", msg + "\n"), self.log_box.see("end")))

    def _refresh_events(self) -> None:
        events = self.db.list_events()
        if not events:
            self.event_menu.configure(values=["No events"])
            self.selected_event_id = None
            return
        labels = [f"{e.name} ({e.slug}) [{e.id}]" for e in events]
        self.event_menu.configure(values=labels)
        if not self.selected_event_id:
            self.event_menu.set(labels[0])
            self.selected_event_id = events[0].id

    def _on_select_event(self, choice: str) -> None:
        if "[" in choice and choice.endswith("]"):
            self.selected_event_id = choice.split("[")[-1][:-1]

    def _on_create_event(self) -> None:
        name = self.evt_name.get().strip()
        slug = self.evt_slug.get().strip().lower().replace(" ", "-")
        date = self.evt_date.get().strip() or "2026-12-23"
        if not name or not slug:
            messagebox.showwarning("Missing fields", "Enter event name and slug.")
            return
        evt = self.db.create_event(Event(name=name, slug=slug, event_date=date))
        self.selected_event_id = evt.id
        self._refresh_events()
        self._log(f"Created event {evt.name} ({evt.id})")

    def _choose_folder(self) -> None:
        path = filedialog.askdirectory(title="Select Event Photo Folder")
        if path:
            self.selected_folder = Path(path)
            self.folder_label.configure(text=str(self.selected_folder))
            self._log(f"Selected folder: {self.selected_folder}")

    def _connect_gdrive(self) -> None:
        try:
            gdrive = GoogleDriveSource(
                client_secrets_path=self.cfg.gdrive_client_secrets,
                token_path=self.cfg.gdrive_token_path,
                download_cache_dir=self.cfg.data_dir / "gdrive_cache",
            )
            folders = gdrive.list_folders()
            self._log(f"Google Drive connected! Top folders: {[f.name for f in folders[:8]]}")
        except Exception as exc:
            messagebox.showerror("Google Drive OAuth", str(exc))

    def _start_indexing(self) -> None:
        drive_input = self.drive_entry.get().strip()
        if not self.selected_event_id or (not self.selected_folder and not drive_input):
            messagebox.showwarning(
                "Missing Selection",
                "Select an event and either choose a local folder or paste a Google Drive folder link/ID.",
            )
            return
        self.start_btn.configure(state="disabled")
        self.pause_btn.configure(state="normal", text="Pause")
        self.cancel_btn.configure(state="normal")

        def worker():
            try:
                if self.recognition is None:
                    self._log("Loading ONNX recognition models...")
                    self.recognition = create_recognition_service(self.cfg)
                    self._log(f"Model ready: {self.recognition.model_version} ({self.recognition.embedder.execution_provider})")

                self.pipeline = LocalIndexingPipeline(
                    settings=self.cfg,
                    metadata_store=self.db,
                    object_store=self.storage,
                    recognition=self.recognition,
                )

                if drive_input:
                    folder_id = extract_drive_folder_id(drive_input)
                    cache_dir = self.cfg.data_dir / "gdrive_cache"
                    gdrive = GoogleDriveSource(
                        client_secrets_path=self.cfg.gdrive_client_secrets,
                        token_path=self.cfg.gdrive_token_path,
                        download_cache_dir=cache_dir,
                    )
                    metas = list(gdrive.list_folder_images(folder_id, recursive=True))
                    self._log(f"Discovered {len(metas)} Drive images in {folder_id}. Streaming batches...")
                    cleanup = bool(self.cleanup_var.get())
                    res = self.pipeline.run(
                        event_id=self.selected_event_id,
                        sources=(gdrive.download_image_resumable(self.selected_event_id, m) for m in metas),
                        total_hint=len(metas),
                        progress_callback=self._on_progress,
                        upload_originals=cleanup,
                        cleanup_cache_dir=cache_dir if cleanup else None,
                    )
                else:
                    src = LocalFolderSource(self.selected_folder)
                    total = src.count_photos()
                    self._log(f"Discovered {total} local images. Starting batch indexing...")
                    res = self.pipeline.run(
                        event_id=self.selected_event_id,
                        sources=src.iter_photos(),
                        total_hint=total,
                        progress_callback=self._on_progress,
                    )
                self._log(f"Indexing finished: status={res.status}, faces={res.detected_faces}, version={res.index_version}")
            except Exception as exc:
                self._log(f"ERROR: {exc}")
            finally:
                self.after(0, lambda: (
                    self.start_btn.configure(state="normal"),
                    self.pause_btn.configure(state="disabled"),
                    self.cancel_btn.configure(state="disabled"),
                ))

        self._worker_thread = threading.Thread(target=worker, daemon=True)
        self._worker_thread.start()

    def _on_progress(self, snap: IndexingProgress) -> None:
        frac = snap.processed_images / max(1, snap.total_discovered)
        gpu_txt = f"{snap.gpu_util_percent:.0f}% ({snap.gpu_mem_used_mb:.0f}MB)" if snap.gpu_util_percent is not None else "CPU"
        eta_txt = f"{snap.eta_seconds:.0f}s" if snap.eta_seconds is not None else "--"
        msg = (
            f"Status: {snap.status.upper()} | {snap.processed_images}/{snap.total_discovered} | "
            f"Faces: {snap.detected_faces} | Failed: {snap.failed_images} | "
            f"{snap.images_per_sec:.1f} img/s | ETA: {eta_txt} | RAM: {snap.ram_used_mb:.0f}MB | GPU: {gpu_txt}"
        )
        self.after(0, lambda: (self.progress_bar.set(frac), self.stats_label.configure(text=msg)))

    def _toggle_pause(self) -> None:
        if not self.pipeline:
            return
        if self.pause_btn.cget("text") == "Pause":
            self.pipeline.pause()
            self.pause_btn.configure(text="Resume")
            self._log("Indexing paused.")
        else:
            self.pipeline.resume()
            self.pause_btn.configure(text="Pause")
            self._log("Indexing resumed.")

    def _cancel_indexing(self) -> None:
        if self.pipeline:
            self.pipeline.cancel()
            self._log("Cancellation requested; saving checkpoint...")

    def _sync_cloud(self) -> None:
        if not self.selected_event_id:
            return

        def worker():
            try:
                if self.recognition is None:
                    self.recognition = create_recognition_service(self.cfg)
                sync = CloudSyncService(settings=self.cfg, metadata_store=self.db, object_store=self.storage)
                res = sync.sync_event(self.selected_event_id, model_version=self.recognition.model_version)
                self._log(
                    f"Cloud sync done! uploaded={res.uploaded_originals}, skipped={res.skipped_existing}, "
                    f"version={res.index_version}, sha256={res.checksum[:12] if res.checksum else 'n/a'}"
                )
            except Exception as exc:
                self._log(f"Sync error: {exc}")

        threading.Thread(target=worker, daemon=True).start()


def launch() -> None:
    app = EventSnapDesktopApp()
    app.mainloop()


if __name__ == "__main__":
    launch()
