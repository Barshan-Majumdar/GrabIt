"""FastAPI entrypoint serving API routes and static website."""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import settings
from backend.db import init_db
from backend.routes.admin_routes import router as admin_router
from backend.routes.download_routes import router as download_router
from backend.services.downloader import (
    download_manager,
    load_cookies_from_env,
    resolve_ffmpeg_location,
    startup_ytdlp_update_check,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_cookies_from_env()
    if settings.STORE_HISTORY:
        init_db()
    download_manager.start_background_cleanup()
    if settings.AUTO_UPDATE_YTDLP:
        threading.Thread(
            target=startup_ytdlp_update_check,
            name="ytdlp-startup-check",
            daemon=True,
        ).start()
    try:
        yield
    finally:
        download_manager.shutdown()


app = FastAPI(title="GrabIt", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_origin_regex=r"^(chrome-extension://[a-z]{32}|moz-extension://[0-9a-fA-F-]{36})$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["Content-Disposition"],
)

app.include_router(download_router)
app.include_router(admin_router)


@app.api_route("/health", methods=["GET", "HEAD"])
def health() -> dict:
    return {"status": "ok", "ffmpeg": bool(resolve_ffmpeg_location())}


@app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
def serve_index():
    index_file = STATIC_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    return {"message": "GrabIt API is running. Static UI not built yet."}


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
