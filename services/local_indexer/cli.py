"""Typer CLI for the EventSnap AI local Windows indexing service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn, TimeRemainingColumn
from rich.table import Table

from packages.eventsnap_core.config import get_settings
from packages.eventsnap_core.db.models import Event, EventStatus
from packages.eventsnap_core.db.sqlite_repo import SQLiteMetadataStore
from packages.eventsnap_core.logging_setup import configure_logging
from packages.eventsnap_core.recognition.calibration import calibrate_from_directory
from packages.eventsnap_core.recognition.factory import create_recognition_service
from packages.eventsnap_core.storage.r2_client import create_object_store
from services.local_indexer.cloud_sync import CloudSyncService
from services.local_indexer.gdrive_source import GoogleDriveSource, extract_drive_folder_id
from services.local_indexer.local_source import LocalFolderSource
from services.local_indexer.pipeline import LocalIndexingPipeline

app = typer.Typer(name="mysnap-indexer", help="MY SNAP Local Indexing & Cloud Sync CLI")
console = Console()


def _deps():
    configure_logging()
    cfg = get_settings()
    db = SQLiteMetadataStore(cfg.sqlite_path)
    storage = create_object_store(cfg)
    return cfg, db, storage


@app.command("create-event")
def create_event(
    name: str = typer.Option(..., help="Display name of the event"),
    slug: str = typer.Option(..., help="URL-safe unique slug"),
    event_date: str = typer.Option(..., help="Event date (YYYY-MM-DD)"),
    threshold: float = typer.Option(0.42, help="Initial cosine similarity threshold"),
) -> None:
    """Create a new event in the local SQLite master database."""
    _, db, _ = _deps()
    existing = db.get_event_by_slug(slug)
    if existing:
        console.print(f"[yellow]Event already exists:[/yellow] {existing.id} ({existing.slug})")
        raise typer.Exit(0)
    evt = db.create_event(
        Event(name=name, slug=slug, event_date=event_date, similarity_threshold=threshold)
    )
    console.print(f"[green]Created event[/green] id={evt.id} slug={evt.slug}")


@app.command("index-local")
def index_local(
    event_id: str = typer.Option(..., help="Event ID (or slug)"),
    folder: Path = typer.Option(..., exists=True, file_okay=False, help="Local photo folder"),
    publish: bool = typer.Option(True, help="Export & verify FAISS bundle when done"),
) -> None:
    """Scan a local folder, generate thumbnails & face embeddings, and build FAISS index."""
    cfg, db, storage = _deps()
    event = db.get_event(event_id) or db.get_event_by_slug(event_id)
    if not event:
        console.print(f"[red]Event not found:[/red] {event_id}")
        raise typer.Exit(1)

    db.update_event(event.id, source_type="local", source_ref=str(folder.resolve()))
    src = LocalFolderSource(folder)
    total = src.count_photos()
    console.print(f"Discovered [bold]{total}[/bold] images in {folder}")

    recognition = create_recognition_service(cfg)
    console.print(
        f"Recognition engine: [cyan]{recognition.model_version}[/cyan] "
        f"(provider={recognition.embedder.execution_provider})"
    )

    pipeline = LocalIndexingPipeline(
        settings=cfg, metadata_store=db, object_store=storage, recognition=recognition
    )

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeRemainingColumn(),
        console=console,
    ) as prog:
        task = prog.add_task("Indexing photos...", total=max(1, total))

        def on_prog(snap):
            prog.update(
                task,
                completed=snap.processed_images,
                description=f"Indexing ({snap.images_per_sec:.1f} img/s | {snap.detected_faces} faces)",
            )

        result = pipeline.run(
            event_id=event.id,
            sources=src.iter_photos(),
            total_hint=total,
            progress_callback=on_prog,
            publish_bundle=publish,
        )

    console.print(
        f"[green]Done![/green] processed={result.processed_images} faces={result.detected_faces} "
        f"skipped={result.skipped_images} failed={result.failed_images} version={result.index_version}"
    )


@app.command("index-gdrive")
def index_gdrive(
    event_id: str = typer.Option(..., help="Event ID or slug"),
    folder_id: str = typer.Option(..., "--folder-id", "--folder", help="Google Drive folder URL or ID"),
    recursive: bool = typer.Option(True, help="Traverse nested Google Drive subfolders"),
    cleanup_cache: bool = typer.Option(
        False,
        help="Upload originals to storage during indexing and delete temporary Drive cache files per batch",
    ),
) -> None:
    """Stream images from an authorized Google Drive folder link/ID and index in bounded batches."""
    cfg, db, storage = _deps()
    event = db.get_event(event_id) or db.get_event_by_slug(event_id)
    if not event:
        console.print(f"[red]Event not found:[/red] {event_id}")
        raise typer.Exit(1)

    resolved_folder_id = extract_drive_folder_id(folder_id)
    db.update_event(event.id, source_type="gdrive", source_ref=resolved_folder_id)

    cache_dir = cfg.data_dir / "gdrive_cache"
    gdrive = GoogleDriveSource(
        client_secrets_path=cfg.gdrive_client_secrets,
        token_path=cfg.gdrive_token_path,
        download_cache_dir=cache_dir,
    )
    metas = list(gdrive.list_folder_images(resolved_folder_id, recursive=recursive))
    console.print(f"Found [bold]{len(metas)}[/bold] images in Drive folder {resolved_folder_id}")

    def source_gen():
        for m in metas:
            yield gdrive.download_image_resumable(event.id, m)

    recognition = create_recognition_service(cfg)
    pipeline = LocalIndexingPipeline(
        settings=cfg, metadata_store=db, object_store=storage, recognition=recognition
    )
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("{task.completed}/{task.total}"),
        TimeRemainingColumn(),
        console=console,
    ) as prog:
        task = prog.add_task("Streaming & indexing Drive photos...", total=max(1, len(metas)))

        def on_prog(snap):
            prog.update(
                task,
                completed=snap.processed_images,
                description=f"Drive Indexing ({snap.images_per_sec:.1f} img/s | {snap.detected_faces} faces)",
            )

        res = pipeline.run(
            event_id=event.id,
            sources=source_gen(),
            total_hint=len(metas),
            progress_callback=on_prog,
            upload_originals=cleanup_cache,
            cleanup_cache_dir=cache_dir if cleanup_cache else None,
        )
    console.print(
        f"[green]Drive indexing complete:[/green] processed={res.processed_images} "
        f"faces={res.detected_faces} failed={res.failed_images} ver={res.index_version}"
    )


@app.command("retry-failed")
def retry_failed(event_id: str = typer.Option(...)) -> None:
    """Reset failed photos to pending and re-run indexing for those local paths."""
    from services.local_indexer.local_source import SourcePhoto

    cfg, db, storage = _deps()
    event = db.get_event(event_id) or db.get_event_by_slug(event_id)
    if not event:
        raise typer.Exit(1)
    from packages.eventsnap_core.db.models import IndexingStatus

    failed = db.list_photos(event.id, status=IndexingStatus.FAILED, limit=50_000)
    db.reset_failed_photos(event.id)
    sources = [
        SourcePhoto(
            filename=p.original_filename,
            local_path=Path(p.local_path),
            file_size=p.file_size,
            drive_file_id=p.drive_file_id,
        )
        for p in failed
        if p.local_path and Path(p.local_path).is_file()
    ]
    if not sources:
        console.print("No retryable local failed photos found.")
        return
    recognition = create_recognition_service(cfg)
    pipeline = LocalIndexingPipeline(
        settings=cfg, metadata_store=db, object_store=storage, recognition=recognition
    )
    res = pipeline.run(event_id=event.id, sources=sources, total_hint=len(sources))
    console.print(f"[green]Retried {len(sources)} photos:[/green] failed={res.failed_images}")


@app.command("sync-cloud")
def sync_cloud(
    event_id: str = typer.Option(...),
    remote_api_url: Optional[str] = typer.Option(None),
    admin_token: Optional[str] = typer.Option(None),
) -> None:
    """Upload originals, thumbnails, and FAISS bundle to cloud storage and mark event READY."""
    cfg, db, storage = _deps()
    event = db.get_event(event_id) or db.get_event_by_slug(event_id)
    if not event:
        raise typer.Exit(1)
    recognition = create_recognition_service(cfg)
    sync = CloudSyncService(settings=cfg, metadata_store=db, object_store=storage)
    res = sync.sync_event(
        event.id,
        model_version=recognition.model_version,
        remote_api_url=remote_api_url,
        admin_token=admin_token,
    )
    console.print(
        f"[green]Cloud sync complete[/green] originals={res.uploaded_originals} "
        f"thumbnails={res.uploaded_thumbnails} skipped={res.skipped_existing} version={res.index_version}"
    )


@app.command("calibrate")
def calibrate(
    samples_dir: Path = typer.Option(..., exists=True, file_okay=False),
    output_json: Optional[Path] = typer.Option(None),
) -> None:
    """Evaluate FAR/FRR across thresholds on labelled sample images (<person_id>/*.jpg)."""
    cfg, _, _ = _deps()
    recognition = create_recognition_service(cfg)
    report = calibrate_from_directory(samples_dir, recognition)
    table = Table(title=f"Threshold Calibration ({report.model_version})")
    table.add_column("Threshold")
    table.add_column("FAR (False Pos)")
    table.add_column("FRR (False Neg)")
    table.add_column("Precision")
    table.add_column("Recall")
    table.add_column("F1")
    for pt in report.curve[::2]:
        table.add_row(
            f"{pt.threshold:.2f}",
            f"{pt.far:.4f}",
            f"{pt.frr:.4f}",
            f"{pt.precision:.4f}",
            f"{pt.recall:.4f}",
            f"{pt.f1:.4f}",
        )
    console.print(table)
    console.print(
        f"Recommended threshold: [bold green]{report.recommended_threshold:.2f}[/bold green] "
        f"(EER={report.eer:.4f} at {report.eer_threshold:.2f})"
    )
    if output_json:
        output_json.write_text(
            json.dumps(
                {
                    "model_version": report.model_version,
                    "recommended_threshold": report.recommended_threshold,
                    "eer": report.eer,
                    "eer_threshold": report.eer_threshold,
                    "curve": [
                        {
                            "threshold": p.threshold,
                            "far": p.far,
                            "frr": p.frr,
                            "precision": p.precision,
                            "recall": p.recall,
                            "f1": p.f1,
                        }
                        for p in report.curve
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )


@app.command("launch-gui")
def launch_gui() -> None:
    """Launch the native Windows 11 CustomTkinter local indexer application."""
    from services.local_indexer.desktop_app import launch

    launch()


if __name__ == "__main__":
    app()
