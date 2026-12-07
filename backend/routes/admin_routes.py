"""Server administration routes: cookies management and yt-dlp updates."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from backend.config import settings
from backend.services.downloader import (
    check_and_update_ytdlp,
    get_ytdlp_version,
    validate_netscape_cookies,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
MAX_COOKIES_BYTES = 5 * 1024 * 1024  # 5 MB


@router.get("/status")
def admin_status() -> dict:
    cookies_configured = settings.COOKIES_PATH.is_file() and settings.COOKIES_PATH.stat().st_size > 0
    cookies_updated_at = None
    if cookies_configured:
        mtime = settings.COOKIES_PATH.stat().st_mtime
        cookies_updated_at = datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()
    return {
        "ytdlp_version": get_ytdlp_version(),
        "cookies_configured": cookies_configured,
        "cookies_updated_at": cookies_updated_at,
        "max_file_mb": settings.MAX_FILE_MB,
        "max_duration_min": settings.MAX_DURATION_MIN,
        "max_concurrent_downloads": settings.MAX_CONCURRENT_DOWNLOADS,
    }


@router.post("/cookies")
async def upload_cookies(file: UploadFile = File(...)) -> dict:
    raw = await file.read(MAX_COOKIES_BYTES + 1)
    if len(raw) > MAX_COOKIES_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="cookies.txt is too large (max 5 MB).",
        )
    try:
        cookie_count = validate_netscape_cookies(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    settings.COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = settings.COOKIES_PATH.with_suffix(".tmp")
    tmp_path.write_bytes(raw)
    tmp_path.replace(settings.COOKIES_PATH)

    return {"ok": True, "cookie_count": cookie_count}


@router.delete("/cookies")
def remove_cookies() -> dict:
    if settings.COOKIES_PATH.exists():
        settings.COOKIES_PATH.unlink()
    return {"ok": True}


@router.post("/update-ytdlp")
async def update_ytdlp() -> dict:
    try:
        return await asyncio.to_thread(check_and_update_ytdlp)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
