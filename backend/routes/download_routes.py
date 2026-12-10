"""Download, media info, progress, file streaming, and history routes."""

from __future__ import annotations

import asyncio
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from backend.config import settings
from backend.db import get_user_history
from backend.security import SlidingWindowRateLimiter, validate_public_url
from backend.services.downloader import (
    _friendly_ytdlp_error,
    download_manager,
    extract_media_info,
)

router = APIRouter(prefix="/api", tags=["downloads"])
user_action_limiter = SlidingWindowRateLimiter(
    max_requests=settings.RATE_LIMIT_PER_MIN, window_seconds=60
)


class InfoRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class DownloadRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2048)
    type: Literal["video", "audio"] | None = None
    quality: str = "best"
    audio_format: Literal["mp3", "m4a"] = "mp3"
    bitrate: Literal[320, 192, 128] = 192
    # Optional legacy parameter compatibility
    format: str | None = None


def _normalize_download_params(body: DownloadRequest) -> tuple[str, str, str, int]:
    if body.type is not None:
        media_type = body.type
        quality = (body.quality or "best").strip().lower()
        if media_type == "video" and quality not in {"best", "1080p", "720p", "480p", "360p"}:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid video quality. Choose best, 1080p, 720p, 480p, or 360p.",
            )
        return media_type, quality, body.audio_format, body.bitrate

    # Fallback if legacy { url, format } is sent
    legacy = (body.format or "best").strip().lower()
    if legacy in {"mp3", "m4a", "audio", "audio only (mp3)"}:
        fmt = "m4a" if legacy == "m4a" else "mp3"
        return "audio", "best", fmt, body.bitrate
    if legacy in {"best", "best (mp4)", "mp4"}:
        return "video", "best", "mp3", body.bitrate
    if legacy in {"1080p", "720p", "480p", "360p"}:
        return "video", legacy, "mp3", body.bitrate
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported format parameter.",
    )


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    host = forwarded or (request.client.host if request.client else "public")
    return f"ip:{host}"


@router.post("/info")
async def get_info(
    body: InfoRequest,
    request: Request,
) -> dict:
    user_action_limiter.check(_client_key(request))
    clean_url = validate_public_url(body.url)
    try:
        return await asyncio.to_thread(extract_media_info, clean_url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=_friendly_ytdlp_error(exc),
        ) from exc


@router.post("/download")
async def start_download(
    body: DownloadRequest,
    request: Request,
) -> dict:
    client = _client_key(request)
    user_action_limiter.check(client)
    clean_url = validate_public_url(body.url)
    media_type, quality, audio_format, bitrate = _normalize_download_params(body)

    job = download_manager.enqueue_download(
        username=client,
        url=clean_url,
        media_type=media_type,
        quality=quality,
        audio_format=audio_format,
        bitrate=bitrate,
    )
    queue_pos = download_manager.get_queue_position(job.job_id)
    return {
        "job_id": job.job_id,
        "status": job.status,
        "queue_position": queue_pos,
        "type": job.media_type,
        "quality": job.requested_quality if media_type == "video" else f"{audio_format}_{bitrate}",
    }


@router.get("/progress/{job_id}")
def get_progress(job_id: str) -> dict:
    job = download_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Download job not found.")

    return {
        "job_id": job.job_id,
        "status": job.status,
        "progress": job.progress,
        "queue_position": download_manager.get_queue_position(job_id),
        "title": job.title,
        "type": job.media_type,
        "quality": job.actual_quality,
        "quality_note": job.quality_note,
        "filename": job.filename,
        "file_size": job.file_size,
        "speed": job.speed,
        "eta": job.eta,
        "error": job.error,
    }


@router.get("/file/{job_id}")
def download_file(job_id: str) -> FileResponse:
    job = download_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Download job not found.")

    if job.status in {"queued", "downloading", "processing"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Download is still in progress.",
        )
    if job.status == "failed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=job.error or "Download failed.",
        )
    if not job.file_path or not job.file_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="File was already downloaded or expired. Start a new download.",
        )

    filename = job.filename or f"download{job.file_path.suffix}"
    ascii_fallback = filename.encode("ascii", "ignore").decode("ascii") or f"download{job.file_path.suffix}"
    content_disposition = f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quote(filename)}"

    ext = job.file_path.suffix.lower()
    media_type = {
        ".mp4": "video/mp4",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
    }.get(ext, "application/octet-stream")

    return FileResponse(
        path=str(job.file_path),
        media_type=media_type,
        headers={"Content-Disposition": content_disposition},
        background=BackgroundTask(download_manager.delete_job_files, job_id),
    )


@router.get("/history")
def get_history(request: Request) -> dict:
    if not settings.STORE_HISTORY:
        return {"items": [], "storage": "local"}
    items = get_user_history(_client_key(request), limit=20)
    return {"items": items, "storage": "server"}
