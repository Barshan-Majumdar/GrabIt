"""Unit and API tests for GrabIt backend."""

from __future__ import annotations

import ipaddress
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

TEST_ROOT = Path(__file__).resolve().parent / ".tmp_test_env"
os.environ["DB_PATH"] = str(TEST_ROOT / "test.db")
os.environ["TEMP_DIR"] = str(TEST_ROOT / "tmp_downloads")
os.environ["COOKIES_PATH"] = str(TEST_ROOT / "cookies.txt")
os.environ["AUTO_UPDATE_YTDLP"] = "false"
os.environ["RATE_LIMIT_PER_MIN"] = "5"
os.environ["STORE_HISTORY"] = "false"

from backend.main import app  # noqa: E402
from backend.routes.download_routes import user_action_limiter  # noqa: E402
from backend.security import _is_disallowed_ip, sanitize_filename, validate_public_url  # noqa: E402
from backend.services.downloader import (  # noqa: E402
    DownloadManager,
    _analyze_formats,
    _base_ydl_opts,
    _friendly_ytdlp_error,
    _select_video_format,
    is_newer_version,
    resolve_js_runtimes,
    validate_netscape_cookies,
)


@pytest.fixture(autouse=True)
def reset_state():
    user_action_limiter.reset()
    yield
    user_action_limiter.reset()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def test_ssrf_blocks_local_and_private_urls():
    for bad in [
        "file:///etc/passwd",
        "ftp://example.com/file.mp4",
        "http://localhost:8000/test",
        "http://127.0.0.1/video",
        "http://10.0.0.5/video",
        "http://192.168.1.1/video",
        "http://172.16.0.1/video",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/video",
    ]:
        with pytest.raises(Exception):
            validate_public_url(bad)


def test_nat64_ssrf_handling():
    assert _is_disallowed_ip(ipaddress.ip_address("64:ff9b::a29f:8ce5")) is False
    assert _is_disallowed_ip(ipaddress.ip_address("64:ff9b::7f00:1")) is True
    assert _is_disallowed_ip(ipaddress.ip_address("64:ff9b::a9fe:a9fe")) is True


def test_sanitize_filename():
    assert sanitize_filename('Hello: World? / Test* "123"') == "Hello World Test 123"
    assert sanitize_filename("   ...   ") == "download"


def test_open_access_endpoints_and_rate_limiting(client: TestClient):
    sample_info = {
        "title": "Sample Video",
        "thumbnail": "https://example.com/thumb.jpg",
        "duration": 42,
        "duration_text": "0:42",
        "uploader": "Tester",
        "webpage_url": "https://example.com/v",
        "extractor": "Generic",
        "has_video": True,
        "has_audio": True,
        "max_height": 720,
        "available_heights": [360, 720],
        "video_formats": [{"value": "best", "label": "Best (MP4)", "height": None, "available": True}],
        "audio_formats": [{"format": "mp3", "label": "MP3", "bitrates": [320, 192, 128]}],
        "formats": ["best", "mp3"],
    }

    with patch("backend.routes.download_routes.validate_public_url", return_value="https://example.com/v"), \
         patch("backend.routes.download_routes.extract_media_info", return_value=sample_info):
        for _ in range(5):
            r = client.post("/api/info", json={"url": "https://example.com/v"})
            assert r.status_code == 200
        r6 = client.post("/api/info", json={"url": "https://example.com/v"})
        assert r6.status_code == 429


def test_quality_fallback_and_audio_only_detection():
    audio_only_info = {
        "formats": [
            {"format_id": "1", "vcodec": "none", "acodec": "mp3", "ext": "mp3", "abr": 128}
        ]
    }
    has_video, has_audio, heights = _analyze_formats(audio_only_info)
    assert has_video is False
    assert has_audio is True
    assert heights == []

    video_720_info = {
        "formats": [
            {"format_id": "18", "vcodec": "avc1", "acodec": "mp4a", "width": 640, "height": 360, "ext": "mp4"},
            {"format_id": "22", "vcodec": "avc1", "acodec": "mp4a", "width": 1280, "height": 720, "ext": "mp4"},
        ]
    }
    selector, actual_q, note = _select_video_format(video_720_info, "1080p")
    assert actual_q == "720p"
    assert note is not None and "720p" in note
    assert "22" in selector


def test_cookies_validation_and_never_exposed(client: TestClient):
    bad_resp = client.post(
        "/api/admin/cookies",
        files={"file": ("cookies.txt", b"not-valid-cookies", "text/plain")},
    )
    assert bad_resp.status_code == 400

    valid_cookie = b"# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1893456000\tPREF\tabc123\n"
    assert validate_netscape_cookies(valid_cookie) == 1

    ok_resp = client.post(
        "/api/admin/cookies",
        files={"file": ("cookies.txt", valid_cookie, "text/plain")},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["cookie_count"] == 1
    assert "abc123" not in ok_resp.text

    status_resp = client.get("/api/admin/status")
    assert status_resp.status_code == 200
    assert status_resp.json()["cookies_configured"] is True
    assert "abc123" not in status_resp.text

    del_resp = client.delete("/api/admin/cookies")
    assert del_resp.status_code == 200


def test_website_and_extension_files(client: TestClient):
    assert client.get("/").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/logo.svg").status_code == 200
    assert client.get("/static/favicon-32.png").status_code == 200
    assert client.get("/static/apple-touch-icon.png").status_code == 200

    ext_root = Path(__file__).resolve().parent.parent / "extension"
    manifest = json.loads((ext_root / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["manifest_version"] == 3
    assert set(manifest["permissions"]) == {"activeTab", "storage", "downloads", "contextMenus"}
    assert "gecko" in manifest["browser_specific_settings"]
    assert (ext_root / manifest["action"]["default_popup"]).is_file()
    assert (ext_root / manifest["background"]["service_worker"]).is_file()
    for script in manifest["background"]["scripts"]:
        assert (ext_root / script).is_file()
    for icon_path in manifest["icons"].values():
        assert (ext_root / icon_path).is_file()


def test_history_defaults_to_browser_localstorage(client: TestClient):
    resp = client.get("/api/history")
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "storage": "local"}


def test_ytdlp_version_comparison():
    assert is_newer_version("2026.12.6", "2026.12.06") is False
    assert is_newer_version("2026.12.06", "2026.12.6") is False
    assert is_newer_version("2026.12.10", "2026.12.06") is True
    assert is_newer_version("2027.1.1", "2026.12.06") is True


def test_health_and_render_cookies_b64(client: TestClient):
    import base64
    from backend.config import settings
    from backend.services.downloader import load_cookies_from_env, resolve_ffmpeg_location

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert isinstance(health.json()["ffmpeg"], bool)
    assert client.head("/health").status_code == 200
    assert client.head("/").status_code == 200
    assert resolve_ffmpeg_location() is not None

    valid_cookie = b"# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t1893456000\tPREF\tabc123\n"
    prev_b64 = settings.COOKIES_B64
    try:
        settings.COOKIES_B64 = base64.b64encode(valid_cookie).decode("ascii")
        assert load_cookies_from_env() is True
        assert settings.COOKIES_PATH.read_bytes() == valid_cookie
    finally:
        settings.COOKIES_B64 = prev_b64
        if settings.COOKIES_PATH.exists():
            settings.COOKIES_PATH.unlink()


def test_friendly_json_decode_error_and_single_fetch_job():
    raw_err = json.JSONDecodeError("Expecting value", "", 0)
    assert "empty or invalid response" in _friendly_ytdlp_error(raw_err).lower()
    wrapped_err = RuntimeError("ERROR: Expecting value: line 1 column 1 (char 0)")
    assert "rate-limiting or bot protection" in _friendly_ytdlp_error(wrapped_err).lower()

    sample_info = {
        "title": "Sample Video",
        "formats": [
            {"format_id": "360", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a", "height": 360}
        ],
        "requested_formats": [{"format_id": "old"}],
        "requested_downloads": [{"filepath": "old.mp4"}],
    }
    calls = {"extract": 0, "process": 0, "download": 0}
    processed_info: dict = {}

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url, download=False):
            calls["extract"] += 1
            assert download is False
            return sample_info

        def process_ie_result(self, ie_result, download=False):
            calls["process"] += 1
            assert download is True
            processed_info.update(ie_result)
            out_path = Path(self.opts["outtmpl"].replace("%(ext)s", "mp4"))
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"fake-mp4-data")
            return ie_result

        def download(self, url_list):
            calls["download"] += 1

    mgr = DownloadManager()
    with patch("backend.services.downloader.yt_dlp.YoutubeDL", FakeYDL), \
         patch.object(mgr._executor, "submit"):
        job = mgr.enqueue_download(
            username="anonymous",
            url="https://example.com/v",
            media_type="video",
            quality="360p",
            audio_format="mp3",
            bitrate=192,
        )
        mgr._run_job(job.job_id)

    try:
        assert calls == {"extract": 1, "process": 1, "download": 0}
        assert "requested_formats" not in processed_info
        assert "requested_downloads" not in processed_info
        assert job.status == "completed"
        assert job.actual_quality == "360p"
    finally:
        mgr.delete_job_files(job.job_id)


def test_info_endpoint_maps_youtube_bot_check_cleanly(client: TestClient):
    bot_exc = RuntimeError(
        "ERROR: [youtube] BayIxHJLFNo: Sign in to confirm you're not a bot. Use --cookies-from-browser or --cookies"
    )
    with patch("backend.routes.download_routes.validate_public_url", return_value="https://www.youtube.com/watch?v=BayIxHJLFNo"), \
         patch("backend.routes.download_routes.extract_media_info", side_effect=bot_exc):
        resp = client.post("/api/info", json={"url": "https://www.youtube.com/watch?v=BayIxHJLFNo"})

    assert resp.status_code == 422
    detail = resp.json()["detail"]
    assert "COOKIES_B64" in detail
    assert "--cookies-from-browser" not in detail


def test_js_runtime_detection_and_format_error_distinction():
    with patch("backend.services.downloader.shutil.which", side_effect=lambda name: f"/usr/bin/{name}" if name == "node" else None):
        runtimes = resolve_js_runtimes()
        opts = _base_ydl_opts()
        assert "node" in runtimes
        assert opts.get("js_runtimes", {}).get("node", {}).get("path") == "/usr/bin/node"

    fmt_msg = _friendly_ytdlp_error(RuntimeError("ERROR: [youtube] abc: Requested format is not available"))
    assert "unavailable or has been removed" not in fmt_msg.lower()
    assert "js runtime" in fmt_msg.lower()

    gone_msg = _friendly_ytdlp_error(RuntimeError("ERROR: [youtube] abc: Video unavailable"))
    assert gone_msg == "This video is unavailable or has been removed."




