"""FastAPI REST API for WP_Scrapper."""

from __future__ import annotations

import logging
import shutil
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

import db
from config import ScrapeConfig
from core.scraper import ScrapeProgress, scrape_site

logger = logging.getLogger(__name__)

app = FastAPI(title="WP_Scrapper API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ─── Startup ───────────────────────────────────────────────
@app.on_event("startup")
def startup():
    db.init_db()


# ─── Request / Response Models ─────────────────────────────
class ScrapeRequest(BaseModel):
    url: str
    output_dir: Optional[str] = None
    new_domain: Optional[str] = None
    use_relative_paths: bool = True
    max_depth: int = 0
    concurrency: int = 1
    delay: float = 1.0
    exclude_patterns: Optional[list[str]] = None
    cdn_patterns: Optional[list[str]] = None
    download_images: bool = True
    download_css: bool = True
    download_js: bool = True
    download_fonts: bool = True
    auth_method: Optional[str] = None
    wp_username: Optional[str] = None
    wp_password: Optional[str] = None
    cookies_file: Optional[str] = None
    use_playwright: bool = False
    optimize_images: bool = False
    image_quality: int = 85
    convert_to_webp: bool = False
    upload_to: Optional[str] = None
    upload_config: Optional[dict] = None


class JobResponse(BaseModel):
    id: str
    status: str
    config: dict
    progress: Optional[dict] = None
    stats: Optional[dict] = None
    error: Optional[str] = None
    created_at: str
    updated_at: str


# ─── Background worker ────────────────────────────────────
def _run_scrape(job_id: str, config: ScrapeConfig) -> None:
    """Execute scrape in background thread."""
    db.update_job_status(job_id, "running")

    def on_progress(p: ScrapeProgress) -> None:
        db.update_job_status(
            job_id,
            "running",
            progress={
                "status": p.status,
                "current_page": p.current_page,
                "total_pages": p.total_pages,
                "current_resource": p.current_resource,
                "total_resources": p.total_resources,
                "message": p.message,
            },
        )

    try:
        stats = scrape_site(config, progress_callback=on_progress)
        db.update_job_status(
            job_id,
            "completed",
            stats={
                "pages_downloaded": stats.pages_downloaded,
                "resources_downloaded": stats.resources_downloaded,
                "resources_skipped": stats.resources_skipped,
                "errors": stats.errors,
                "total_bytes": stats.total_bytes,
                "elapsed_seconds": stats.elapsed_seconds,
                "output_dir": stats.output_dir,
            },
        )

        # Upload if configured
        if config.upload_to:
            db.update_job_status(job_id, "uploading")
            from uploaders import get_uploader

            uploader = get_uploader(config.upload_to, config.upload_config or {})
            uploader.upload(stats.output_dir)
            db.update_job_status(job_id, "completed")

    except Exception as exc:
        logger.error("Job %s failed: %s", job_id, exc, exc_info=True)
        db.update_job_status(job_id, "failed", error=str(exc))


# ─── Endpoints ─────────────────────────────────────────────
@app.post("/scrape", response_model=JobResponse, status_code=201)
def start_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks):
    """Start a new scraping job."""
    config_data = req.model_dump(exclude_none=True)
    config = ScrapeConfig(**config_data)

    job_id = uuid.uuid4().hex[:12]
    job = db.create_job(job_id, config_data)

    background_tasks.add_task(_run_scrape, job_id, config)

    return JobResponse(**job)


@app.get("/status/{job_id}", response_model=JobResponse)
def get_status(job_id: str):
    """Get job status and progress."""
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobResponse(**job)


@app.get("/jobs", response_model=list[JobResponse])
def list_jobs(limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0)):
    """List all jobs."""
    jobs = db.list_jobs(limit=limit, offset=offset)
    return [JobResponse(**j) for j in jobs]


@app.delete("/jobs/{job_id}")
def delete_job(job_id: str):
    """Delete a job record and optionally its output files."""
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Clean up output directory if stats contains the path
    if job.get("stats") and job["stats"].get("output_dir"):
        output = Path(job["stats"]["output_dir"])
        if output.is_dir():
            shutil.rmtree(output, ignore_errors=True)

    db.delete_job(job_id)
    return {"detail": "Job deleted"}


@app.get("/download/{job_id}")
def download_job(job_id: str):
    """Download the scraped site as a zip file."""
    job = db.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job["status"] != "completed":
        raise HTTPException(status_code=400, detail="Job not completed yet")
    if not job.get("stats") or not job["stats"].get("output_dir"):
        raise HTTPException(status_code=400, detail="No output directory found")

    output_dir = Path(job["stats"]["output_dir"])
    if not output_dir.is_dir():
        raise HTTPException(status_code=404, detail="Output directory no longer exists")

    # Create a zip of the output directory
    zip_path = output_dir.parent / f"{output_dir.name}.zip"
    if not zip_path.exists():
        shutil.make_archive(str(output_dir), "zip", str(output_dir))

    return FileResponse(
        str(zip_path),
        media_type="application/zip",
        filename=f"{output_dir.name}.zip",
    )


# ─── Run directly ─────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
