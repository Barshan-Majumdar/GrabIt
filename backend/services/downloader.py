"""yt-dlp integration, download job queue, progress tracking, and temp file cleanup."""

from __future__ import annotations

import base64
import copy
import json
import logging
import shutil
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
import yt_dlp

from backend.config import BASE_DIR, settings
from backend.db import record_download, update_download_status
from backend.security import sanitize_filename

logger = logging.getLogger("downloader.service")

STANDARD_VIDEO_QUALITIES = [
    ("best", "Best (MP4)", None),
    ("1080p", "1080p (MP4)", 1080),
    ("720p", "720p (MP4)", 720),
    ("480p", "480p (MP4)", 480),
    ("360p", "360p (MP4)", 360),
]

AUDIO_FORMATS = [
    {"format": "mp3", "label": "MP3", "bitrates": [320, 192, 128]},
    {"format": "m4a", "label": "M4A", "bitrates": [320, 192, 128]},
]

AUDIO_ONLY_EXTENSIONS = {"mp3", "m4a", "aac", "ogg", "opus", "wav", "flac", "weba"}


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def format_duration(seconds: int | float | None) -> str:
    if seconds is None:
        return "Unknown"
    total = max(0, int(round(seconds)))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def _effective_height(fmt: dict[str, Any]) -> int:
    w = fmt.get("width") or 0
    h = fmt.get("height") or 0
    if w > 0 and h > 0:
        return int(min(w, h))
    if h > 0:
        return int(h)
    return 0


def _is_video_format(fmt: dict[str, Any]) -> bool:
    vcodec = fmt.get("vcodec")
    if vcodec == "none":
        return False
    if vcodec is not None:
        return True
    ext = (fmt.get("ext") or "").lower()
    if fmt.get("height") and ext not in AUDIO_ONLY_EXTENSIONS:
        return True
    return False


def _is_audio_format(fmt: dict[str, Any]) -> bool:
    acodec = fmt.get("acodec")
    if acodec == "none":
        return False
    if acodec is not None:
        return True
    ext = (fmt.get("ext") or "").lower()
    return ext in AUDIO_ONLY_EXTENSIONS


def resolve_ffmpeg_location() -> str | None:
    """Locate bundled ./bin/ffmpeg (Render) or FFMPEG_PATH, else fall back to PATH."""
    if settings.FFMPEG_PATH:
        candidate = Path(settings.FFMPEG_PATH)
        if candidate.exists():
            return str(candidate.parent if candidate.is_file() else candidate)
    for exe_name in ("ffmpeg", "ffmpeg.exe"):
        bundled = BASE_DIR / "bin" / exe_name
        if bundled.is_file():
            return str(bundled.parent)
    which = shutil.which("ffmpeg")
    return str(Path(which).parent) if which else None


def resolve_js_runtimes() -> dict[str, dict[str, str]]:
    """Locate bundled ./bin/deno (Render) or system JS runtimes for yt-dlp EJS."""
    runtimes: dict[str, dict[str, str]] = {}
    for exe_name in ("deno", "deno.exe"):
        bundled_deno = BASE_DIR / "bin" / exe_name
        if bundled_deno.is_file():
            runtimes["deno"] = {"path": str(bundled_deno)}
            break
    for runtime_name in ("deno", "node", "bun", "quickjs"):
        if runtime_name in runtimes:
            continue
        found = shutil.which(runtime_name)
        if found:
            runtimes[runtime_name] = {"path": found}
    return runtimes


def _base_ydl_opts() -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 30,
        "retries": 3,
        "fragment_retries": 3,
        "max_filesize": settings.MAX_FILE_MB * 1024 * 1024,
        "restrictfilenames": False,
        "windowsfilenames": True,
    }
    ffmpeg_loc = resolve_ffmpeg_location()
    if ffmpeg_loc:
        opts["ffmpeg_location"] = ffmpeg_loc
    js_runtimes = resolve_js_runtimes()
    if js_runtimes:
        opts["js_runtimes"] = js_runtimes
    # Pass cookies.txt only when present and non-empty; never log its path or content.
    if settings.COOKIES_PATH.is_file() and settings.COOKIES_PATH.stat().st_size > 0:
        opts["cookiefile"] = str(settings.COOKIES_PATH)
    return opts


def _unwrap_info(raw_info: dict[str, Any] | None) -> dict[str, Any]:
    if not raw_info:
        raise ValueError("Could not extract media metadata from that URL.")
    if raw_info.get("_type") == "playlist":
        entries = [e for e in (raw_info.get("entries") or []) if e]
        if not entries:
            raise ValueError("Playlist or page contains no downloadable media.")
        return entries[0]
    return raw_info


def _analyze_formats(info: dict[str, Any]) -> tuple[bool, bool, list[int]]:
    formats = info.get("formats") or []
    video_heights: set[int] = set()
    has_video = False
    has_audio = False

    for fmt in formats:
        if _is_video_format(fmt):
            has_video = True
            h = _effective_height(fmt)
            if h > 0:
                video_heights.add(h)
        if _is_audio_format(fmt):
            has_audio = True

    if not formats:
        ext = (info.get("ext") or "").lower()
        vcodec = info.get("vcodec")
        if vcodec == "none" or ext in AUDIO_ONLY_EXTENSIONS:
            has_video = False
            has_audio = True
        else:
            has_video = True
            has_audio = True
            h = _effective_height(info)
            if h > 0:
                video_heights.add(h)

    if not has_video and not has_audio:
        has_audio = True

    return has_video, has_audio, sorted(video_heights)


def _check_limits_from_info(info: dict[str, Any]) -> None:
    duration = info.get("duration")
    if duration is not None and duration > settings.MAX_DURATION_MIN * 60:
        raise ValueError(
            f"Media duration ({format_duration(duration)}) exceeds the {settings.MAX_DURATION_MIN} minute limit."
        )


def extract_media_info(url: str) -> dict[str, Any]:
    """Fetch metadata and available video/audio options without downloading."""
    opts = _base_ydl_opts()
    opts["skip_download"] = True

    with yt_dlp.YoutubeDL(opts) as ydl:
        raw_info = ydl.extract_info(url, download=False)
    info = _unwrap_info(raw_info)
    _check_limits_from_info(info)

    has_video, has_audio, available_heights = _analyze_formats(info)
    max_height = max(available_heights) if available_heights else None

    video_formats: list[dict[str, Any]] = []
    if has_video:
        for value, label, target_h in STANDARD_VIDEO_QUALITIES:
            available = True
            if target_h is not None and max_height is not None:
                available = max_height >= target_h
            video_formats.append(
                {
                    "value": value,
                    "label": label,
                    "height": target_h,
                    "available": available,
                }
            )

    audio_formats = [dict(item) for item in AUDIO_FORMATS]
    legacy_formats = [item["value"] for item in video_formats] + ["mp3", "m4a"]

    return {
        "title": info.get("title") or "Untitled Media",
        "thumbnail": info.get("thumbnail") or "",
        "duration": info.get("duration"),
        "duration_text": format_duration(info.get("duration")),
        "uploader": info.get("uploader") or info.get("channel") or "",
        "webpage_url": info.get("webpage_url") or url,
        "extractor": info.get("extractor_key") or info.get("extractor") or "",
        "has_video": has_video,
        "has_audio": has_audio,
        "max_height": max_height,
        "available_heights": available_heights,
        "video_formats": video_formats,
        "audio_formats": audio_formats,
        "formats": legacy_formats,
    }


def _select_video_format(
    info: dict[str, Any], requested_quality: str
) -> tuple[str, str, str | None]:
    """Return (yt-dlp format selector, actual_quality_label, optional user note)."""
    has_video, _, available_heights = _analyze_formats(info)
    if not has_video:
        raise ValueError("This source has no video stream (audio only). Please select Audio mode.")

    normalized = (requested_quality or "best").strip().lower()
    if normalized == "best":
        return "bv*+ba/b", "best", None

    if normalized.endswith("p") and normalized[:-1].isdigit():
        target_h = int(normalized[:-1])
    else:
        return "bv*+ba/b", "best", None

    actual_h = target_h
    quality_note: str | None = None

    if available_heights:
        le_heights = [h for h in available_heights if h <= target_h]
        if le_heights:
            actual_h = max(le_heights)
            if actual_h < target_h:
                quality_note = (
                    f"{normalized} is not available for this video; "
                    f"selected nearest lower quality ({actual_h}p)."
                )
        else:
            actual_h = min(available_heights)
            quality_note = (
                f"{normalized} is not available for this video; "
                f"selected lowest available quality ({actual_h}p)."
            )

    formats = info.get("formats") or []
    video_candidates = [
        f for f in formats if _is_video_format(f) and _effective_height(f) == actual_h
    ]
    if not video_candidates:
        video_candidates = [
            f for f in formats if _is_video_format(f) and 0 < _effective_height(f) <= actual_h
        ]

    audio_only_candidates = [
        f for f in formats if _is_audio_format(f) and not _is_video_format(f)
    ]

    def _video_rank(fmt: dict[str, Any]) -> tuple[int, int, int, float]:
        vcodec = (fmt.get("vcodec") or "").lower()
        is_h264 = 1 if ("avc" in vcodec or "h264" in vcodec) else 0
        is_mp4 = 1 if (fmt.get("ext") or "").lower() == "mp4" else 0
        has_own_audio = 1 if _is_audio_format(fmt) else 0
        tbr = float(fmt.get("tbr") or fmt.get("vbr") or 0.0)
        return (_effective_height(fmt), is_h264, is_mp4, tbr + (0.01 * has_own_audio))

    def _audio_rank(fmt: dict[str, Any]) -> tuple[int, float]:
        is_m4a = 1 if (fmt.get("ext") or "").lower() in {"m4a", "mp4"} else 0
        abr = float(fmt.get("abr") or fmt.get("tbr") or 0.0)
        return (is_m4a, abr)

    fallback = f"bv*[height<={actual_h}]+ba/b[height<={actual_h}]/bv*+ba/b"
    if video_candidates:
        best_v = max(video_candidates, key=_video_rank)
        v_id = best_v.get("format_id")
        if v_id:
            if _is_audio_format(best_v) and not audio_only_candidates:
                selector = f"{v_id}/{fallback}"
            elif audio_only_candidates:
                best_a = max(audio_only_candidates, key=_audio_rank)
                a_id = best_a.get("format_id")
                if a_id:
                    selector = f"{v_id}+{a_id}/{v_id}/{fallback}"
                else:
                    selector = fallback
            else:
                selector = f"{v_id}+ba/{v_id}/{fallback}"
            return selector, f"{actual_h}p", quality_note

    return fallback, f"{actual_h}p", quality_note


@dataclass
class DownloadJob:
    job_id: str
    username: str
    url: str
    media_type: str  # "video" | "audio"
    requested_quality: str
    actual_quality: str
    audio_format: str
    bitrate: int
    status: str = "queued"
    progress: float = 0.0
    speed: str | None = None
    eta: int | None = None
    title: str = "Preparing download..."
    quality_note: str | None = None
    filename: str | None = None
    file_path: Path | None = None
    file_size: int | None = None
    error: str | None = None
    created_at: str = field(default_factory=_utc_now_iso)
    completed_at: float | None = None


class DownloadManager:
    """Manages bounded concurrent yt-dlp downloads, progress state, and file cleanup."""

    def __init__(self, max_workers: int = settings.MAX_CONCURRENT_DOWNLOADS) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, DownloadJob] = {}
        self._pending_queue: list[str] = []
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="ytdlp-worker")
        self._stop_event = threading.Event()
        self._cleanup_thread: threading.Thread | None = None

    def start_background_cleanup(self) -> None:
        if self._cleanup_thread and self._cleanup_thread.is_alive():
            return
        self._stop_event.clear()
        self._cleanup_thread = threading.Thread(
            target=self._cleanup_loop, name="temp-cleanup", daemon=True
        )
        self._cleanup_thread.start()

    def shutdown(self) -> None:
        self._stop_event.set()
        self._executor.shutdown(wait=False, cancel_futures=False)

    def _cleanup_loop(self) -> None:
        while not self._stop_event.wait(timeout=300):
            try:
                self.cleanup_expired_files()
            except Exception as exc:
                logger.warning("Cleanup loop error: %s", exc)

    def cleanup_expired_files(self) -> int:
        cutoff = time.time() - (settings.FILE_TTL_MINUTES * 60)
        removed = 0
        if settings.TEMP_DIR.exists():
            for child in settings.TEMP_DIR.iterdir():
                try:
                    if child.stat().st_mtime < cutoff:
                        if child.is_dir():
                            shutil.rmtree(child, ignore_errors=True)
                        else:
                            child.unlink(missing_ok=True)
                        removed += 1
                        with self._lock:
                            job = self._jobs.get(child.name)
                            if job and job.status == "completed":
                                job.file_path = None
                                job.status = "expired"
                except OSError:
                    continue
        return removed

    def enqueue_download(
        self,
        username: str,
        url: str,
        media_type: str,
        quality: str = "best",
        audio_format: str = "mp3",
        bitrate: int = 192,
    ) -> DownloadJob:
        job_id = uuid.uuid4().hex[:16]
        quality_label = quality if media_type == "video" else f"{audio_format.upper()} {bitrate}k"
        file_ext = "mp4" if media_type == "video" else audio_format

        job = DownloadJob(
            job_id=job_id,
            username=username,
            url=url,
            media_type=media_type,
            requested_quality=quality,
            actual_quality=quality_label,
            audio_format=audio_format,
            bitrate=bitrate,
        )

        with self._lock:
            self._jobs[job_id] = job
            self._pending_queue.append(job_id)

        if settings.STORE_HISTORY:
            record_download(
                job_id=job_id,
                username=username,
                url=url,
                title=job.title,
                media_type=media_type,
                quality=quality_label,
                file_ext=file_ext,
                status="queued",
            )

        self._executor.submit(self._run_job, job_id)
        return job

    def get_job(self, job_id: str) -> DownloadJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def get_queue_position(self, job_id: str) -> int | None:
        with self._lock:
            if job_id in self._pending_queue:
                return self._pending_queue.index(job_id) + 1
            return None

    def delete_job_files(self, job_id: str) -> None:
        job_dir = settings.TEMP_DIR / job_id
        if job_dir.exists():
            shutil.rmtree(job_dir, ignore_errors=True)
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.file_path = None

    def _update_job(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return
            for key, value in kwargs.items():
                setattr(job, key, value)

    def _run_job(self, job_id: str) -> None:
        with self._lock:
            if job_id in self._pending_queue:
                self._pending_queue.remove(job_id)
            job = self._jobs.get(job_id)
            if not job:
                return
            job.status = "downloading"
            job.progress = 1.0

        job_dir = settings.TEMP_DIR / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        try:
            probe_opts = _base_ydl_opts()
            probe_opts["skip_download"] = True
            with yt_dlp.YoutubeDL(probe_opts) as ydl:
                raw_info = ydl.extract_info(job.url, download=False)
            info = _unwrap_info(raw_info)
            _check_limits_from_info(info)

            title = info.get("title") or "Untitled Media"
            clean_title = sanitize_filename(title)
            self._update_job(job_id, title=title, progress=3.0)

            ydl_opts = _base_ydl_opts()
            ydl_opts["outtmpl"] = str(job_dir / "media.%(ext)s")

            def progress_hook(data: dict[str, Any]) -> None:
                st = data.get("status")
                if st == "downloading":
                    total = data.get("total_bytes") or data.get("total_bytes_estimate") or 0
                    downloaded = data.get("downloaded_bytes") or 0
                    pct = 5.0
                    if total > 0:
                        pct = min(89.0, max(5.0, (downloaded / total) * 84.0 + 5.0))
                    self._update_job(
                        job_id,
                        status="downloading",
                        progress=round(pct, 1),
                        speed=data.get("_speed_str"),
                        eta=data.get("eta"),
                    )
                elif st == "finished":
                    self._update_job(job_id, status="processing", progress=90.0)

            def postprocessor_hook(data: dict[str, Any]) -> None:
                st = data.get("status")
                if st == "started":
                    self._update_job(job_id, status="processing", progress=93.0)
                elif st == "finished":
                    self._update_job(job_id, status="processing", progress=98.0)

            ydl_opts["progress_hooks"] = [progress_hook]
            ydl_opts["postprocessor_hooks"] = [postprocessor_hook]

            if job.media_type == "video":
                selector, actual_q, note = _select_video_format(info, job.requested_quality)
                expected_ext = "mp4"
                ydl_opts["format"] = selector
                ydl_opts["merge_output_format"] = "mp4"
                ydl_opts["postprocessors"] = [
                    {"key": "FFmpegVideoConvertor", "preferedformat": "mp4"},
                    {"key": "FFmpegMetadata", "add_metadata": True},
                ]
                self._update_job(job_id, actual_quality=actual_q, quality_note=note)
                if settings.STORE_HISTORY:
                    update_download_status(job_id, "downloading", title=title, quality=actual_q, file_ext="mp4")
            else:
                expected_ext = job.audio_format
                quality_label = f"{job.audio_format.upper()} {job.bitrate}k"
                ydl_opts["format"] = "bestaudio/best"
                has_thumb = bool(info.get("thumbnail"))
                ydl_opts["writethumbnail"] = has_thumb
                postprocessors: list[dict[str, Any]] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": job.audio_format,
                        "preferredquality": str(job.bitrate),
                    },
                    {"key": "FFmpegMetadata", "add_metadata": True},
                ]
                if has_thumb:
                    postprocessors.append({"key": "EmbedThumbnail"})
                ydl_opts["postprocessors"] = postprocessors
                self._update_job(job_id, actual_quality=quality_label)
                if settings.STORE_HISTORY:
                    update_download_status(
                        job_id, "downloading", title=title, quality=quality_label, file_ext=expected_ext
                    )

            # Reuse already-extracted metadata instead of re-fetching the webpage,
            # preventing duplicate hits that can trigger rate-limits or empty responses.
            info_copy = copy.deepcopy(info)
            info_copy.pop("requested_formats", None)
            info_copy.pop("requested_downloads", None)
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.process_ie_result(info_copy, download=True)

            output_file = self._find_output_file(job_dir, expected_ext)
            if not output_file or not output_file.is_file():
                raise RuntimeError("Download finished, but output media file was not created.")

            size_bytes = output_file.stat().st_size
            max_bytes = settings.MAX_FILE_MB * 1024 * 1024
            if size_bytes > max_bytes:
                raise ValueError(
                    f"Output file ({size_bytes / (1024 * 1024):.1f} MB) exceeds the {settings.MAX_FILE_MB} MB limit."
                )

            download_name = f"{clean_title}.{output_file.suffix.lstrip('.')}"
            self._update_job(
                job_id,
                status="completed",
                progress=100.0,
                filename=download_name,
                file_path=output_file,
                file_size=size_bytes,
                completed_at=time.time(),
            )
            if settings.STORE_HISTORY:
                update_download_status(
                    job_id,
                    "completed",
                    title=title,
                    file_ext=output_file.suffix.lstrip("."),
                )
        except Exception as exc:
            err_msg = _friendly_ytdlp_error(exc)
            logger.warning("Download job %s failed: %s (raw=%r)", job_id, err_msg, exc, exc_info=True)
            shutil.rmtree(job_dir, ignore_errors=True)
            self._update_job(
                job_id,
                status="failed",
                progress=0.0,
                error=err_msg,
                file_path=None,
            )
            if settings.STORE_HISTORY:
                update_download_status(job_id, "failed", error=err_msg)

    @staticmethod
    def _find_output_file(job_dir: Path, expected_ext: str) -> Path | None:
        preferred = job_dir / f"media.{expected_ext}"
        if preferred.is_file():
            return preferred
        media_files = [
            p
            for p in job_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".mp4", ".mp3", ".m4a", ".webm", ".mkv"}
        ]
        if not media_files:
            return None
        return max(media_files, key=lambda p: p.stat().st_size)


def _friendly_ytdlp_error(exc: Exception) -> str:
    msg = str(exc).strip()
    lower = msg.lower()
    if (
        isinstance(exc, json.JSONDecodeError)
        or "expecting value: line 1 column 1" in lower
        or "jsondecodeerror" in lower
    ):
        return (
            "The source site or CDN returned an empty or invalid response "
            "(often caused by temporary rate-limiting or bot protection). "
            "Please retry in a moment or try another quality."
        )
    if "file is larger than max-filesize" in lower or "exceeds the" in lower:
        return msg
    if (
        "sign in to confirm" in lower
        or "not a bot" in lower
        or "login required" in lower
        or "cookies" in lower
    ):
        return (
            "YouTube or this site is requesting sign-in cookies (common on cloud servers like Render). "
            "Set a valid COOKIES_B64 env variable on Render or add data/cookies.txt locally."
        )
    if "private video" in lower or "age-restricted" in lower:
        return "This video is private or age-restricted. A valid cookies.txt (or COOKIES_B64 on Render) is required."
    if "unsupported url" in lower:
        return "This URL is not supported or does not contain downloadable media."
    if "requested format is not available" in lower or "no video formats found" in lower:
        return (
            "No compatible media stream was returned for this video. "
            "If using cookies on Render, ensure yt-dlp-ejs and a JS runtime (deno/node) are available, or retry."
        )
    if (
        "video unavailable" in lower
        or "this video is not available" in lower
        or "has been removed" in lower
    ):
        return "This video is unavailable or has been removed."
    return msg or "Download failed due to an unexpected error."


def validate_netscape_cookies(content: bytes) -> int:
    """Validate Netscape cookies.txt format and return number of cookie entries."""
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("cookies.txt must be UTF-8 encoded text.") from exc

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError("cookies.txt is empty.")

    cookie_rows = 0
    for line in lines:
        if line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 7:
            raise ValueError(
                "Invalid Netscape cookie format: each non-comment line must have 7 tab-separated columns."
            )
        cookie_rows += 1

    if cookie_rows == 0:
        raise ValueError("cookies.txt does not contain any cookie entries.")
    return cookie_rows


def load_cookies_from_env() -> bool:
    """Decode optional COOKIES_B64 env var into COOKIES_PATH without logging its contents."""
    b64 = settings.COOKIES_B64
    if not b64:
        return False
    try:
        raw = base64.b64decode(b64, validate=True)
        validate_netscape_cookies(raw)
        settings.COOKIES_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = settings.COOKIES_PATH.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(settings.COOKIES_PATH)
        return True
    except Exception:
        logger.warning("Ignoring invalid COOKIES_B64 environment variable.")
        return False


def _version_tuple(version_str: str) -> tuple[int, ...]:
    parts: list[int] = []
    for token in (version_str or "").strip().split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def is_newer_version(candidate: str, current: str) -> bool:
    cand_t = _version_tuple(candidate)
    curr_t = _version_tuple(current)
    if cand_t and curr_t:
        return cand_t > curr_t
    return bool(candidate and candidate != current)


def get_ytdlp_version() -> str:
    return getattr(yt_dlp.version, "__version__", "unknown")


def check_and_update_ytdlp() -> dict[str, Any]:
    """Upgrade yt-dlp using pip (no user input, no shell=True) and report versions."""
    before = get_ytdlp_version()
    proc = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--upgrade", "yt-dlp"],
        capture_output=True,
        text=True,
        shell=False,
        timeout=120,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "pip upgrade failed").strip()
        raise RuntimeError(f"yt-dlp update failed: {err[:300]}")

    # Inspect installed version in a fresh interpreter check since yt_dlp is already imported
    ver_proc = subprocess.run(
        [sys.executable, "-c", "import yt_dlp; print(yt_dlp.version.__version__)"],
        capture_output=True,
        text=True,
        shell=False,
        timeout=15,
    )
    after = ver_proc.stdout.strip() if ver_proc.returncode == 0 else before
    updated = is_newer_version(after, before)
    return {
        "previous_version": before,
        "current_version": after,
        "updated": updated,
        "restart_recommended": updated,
    }


def startup_ytdlp_update_check() -> None:
    """Check PyPI for a newer yt-dlp release on startup and upgrade if needed."""
    try:
        current = get_ytdlp_version()
        resp = httpx.get("https://pypi.org/pypi/yt-dlp/json", timeout=8.0)
        if resp.status_code == 200:
            latest = resp.json().get("info", {}).get("version")
            if latest and is_newer_version(latest, current):
                logger.info("Newer yt-dlp %s found (current %s); updating...", latest, current)
                result = check_and_update_ytdlp()
                logger.info("yt-dlp startup update result: %s", result)
            else:
                logger.info("yt-dlp %s is up to date.", current)
    except Exception as exc:
        logger.info("Skipping yt-dlp startup update check: %s", exc)


download_manager = DownloadManager()
