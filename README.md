# GrabIt — All-Platform Video & Audio Downloader

A fast, self-hosted video and audio downloader supporting YouTube, Instagram, X (Twitter), TikTok, Reddit, Vimeo, SoundCloud, and hundreds of other sites. Built with **FastAPI**, **yt-dlp**, and **ffmpeg**, featuring a responsive web interface and a unified **Manifest V3** browser extension for Chrome and Firefox.

> **Disclaimer:** For personal and educational use only. Respect copyright laws and platform Terms of Service.

---

## Features

- **Video Downloads (`.mp4`):** `Best`, `1080p`, `720p`, `480p`, and `360p` — merges the best video and audio streams with `ffmpeg`. Automatically disables unavailable higher resolutions and selects the nearest lower quality when needed.
- **Audio Extraction (`.mp3` / `.m4a`):** `320`, `192`, and `128` kbps with embedded cover art and title/artist metadata via `FFmpegExtractAudio`, `FFmpegMetadata`, and `EmbedThumbnail`. Automatically switches to audio-only mode for audio-only sources (e.g., SoundCloud).
- **Zero Server Storage:** Files stream directly to the user's Downloads folder and temporary scratch files are deleted immediately after transfer (with an automatic TTL cleanup sweep). Download history is stored locally in the browser's `localStorage`.
- **Responsive Web UI:** Built with plain HTML/CSS/JS — adapts smoothly from `320px` mobile screens to wide desktop layouts, featuring live media previews, spring-animated controls, and real-time download progress.
- **Cross-Browser Extension (MV3):** Single codebase for Chrome, Edge, and Firefox with active-tab URL auto-fill, popup controls, toolbar badge status, and right-click context menus (`Download video` / `Download audio only`).
- **Built-in Protections:** Blocks `localhost` and private/internal IPs (SSRF protection), enforces per-IP rate limiting (5 req/min), caps concurrent downloads at 2 (queuing additional requests), and validates file size and duration limits.

---

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, Uvicorn, `yt-dlp` (Python API), `ffmpeg`
- **Frontend:** Vanilla HTML, CSS, JavaScript (served directly by FastAPI, no build step)
- **Browser Extension:** Manifest V3, Vanilla JS, `webextension-polyfill`
- **Tests:** `pytest`, FastAPI `TestClient`

---

## 1. Run Locally

### Prerequisites

1. **Python 3.11+**
   - **Windows:** Download from [python.org](https://www.python.org/downloads/) (check **Add python.exe to PATH**).
   - **macOS:** `brew install python@3.12`
   - **Linux (Ubuntu/Debian):** `sudo apt update && sudo apt install -y python3 python3-venv python3-pip`

2. **ffmpeg** (required for MP4 muxing and MP3/M4A conversion)
   - **Windows:**
     ```powershell
     winget install Gyan.FFmpeg
     ```
   - **macOS:**
     ```bash
     brew install ffmpeg
     ```
   - **Linux (Ubuntu/Debian):**
     ```bash
     sudo apt update && sudo apt install -y ffmpeg
     ```
   Verify installation with `ffmpeg -version`.

### Setup & Start

1. Install dependencies into a virtual environment (or let the start script do it automatically):
   ```bash
   python -m venv venv
   # Windows:
   venv\Scripts\activate
   # macOS / Linux:
   source venv/bin/activate

   pip install -r requirements.txt
   ```

2. Start the server:
   - **Windows:**
     ```powershell
     .\start.bat
     ```
   - **macOS / Linux:**
     ```bash
     chmod +x start.sh && ./start.sh
     ```

3. Open **http://localhost:8765** in your browser.

*(Optional: copy `.env.example` to `.env` if you want to override defaults such as `PORT`, `MAX_FILE_MB`, `MAX_DURATION_MIN`, or `RATE_LIMIT_PER_MIN`.)*

---

## 2. Deploy Free on Render

The repository includes [`render.yaml`](render.yaml) and [`build.sh`](build.sh) (installs Python dependencies and downloads static Linux `ffmpeg`/`ffprobe` into `./bin/` without Docker):

1. Push the repository to GitHub.
2. On [render.com](https://render.com), click **New + -> Blueprint** (or **New + -> Web Service**) and connect your repository.
   - **Build Command:** `chmod +x build.sh && ./build.sh`
   - **Start Command:** `uvicorn backend.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path:** `/health`
3. Open your deployed `https://<your-app>.onrender.com` URL.

*(Note: cloud datacenter IPs may occasionally trigger bot checks on some sites unless a Netscape `cookies.txt` is supplied via `COOKIES_PATH` or `COOKIES_B64`.)*

---

## 3. Load the Browser Extension

### Chrome / Edge / Brave
1. Open `chrome://extensions`
2. Enable **Developer mode**.
3. Click **Load unpacked** and select the `extension/` folder.
4. Pin **GrabIt** to the toolbar and click it (defaults to `http://localhost:8765`; use the gear icon to point it at your deployed Render URL).

### Firefox
**Temporary (for testing):**
1. Open `about:debugging#/runtime/this-firefox`
2. Click **Load Temporary Add-on...**
3. Select `extension/manifest.json`.

**Permanent (signed unlisted add-on via AMO):**
1. Zip the files *inside* `extension/` (`manifest.json`, `popup.html`, `popup.css`, `popup.js`, `background.js`, `icons/`, `vendor/`).
2. Submit at [addons.mozilla.org/developers](https://addons.mozilla.org/developers/) choosing **On your own** distribution to receive a signed `.xpi` file.

---

## Project Structure

```text
├── backend/
│   ├── main.py                  # FastAPI entrypoint, CORS, lifespan & static hosting
│   ├── config.py                # Environment configuration & defaults
│   ├── db.py                    # Optional SQLite history store (disabled by default)
│   ├── security.py              # SSRF URL validator, rate limiter, filename cleaner
│   ├── services/
│   │   └── downloader.py        # yt-dlp Python API, 2-slot queue, ffmpeg & cleanup
│   ├── routes/
│   │   ├── download_routes.py   # /api/info, /api/download, /api/progress, /api/file
│   │   └── admin_routes.py      # /api/admin/status, cookies & yt-dlp update endpoints
│   └── static/                  # Responsive web UI, SVG logo & favicons
├── extension/                   # Chrome & Firefox Manifest V3 extension
│   ├── manifest.json
│   ├── background.js
│   ├── popup.html / popup.css / popup.js
│   ├── vendor/browser-polyfill.min.js
│   └── icons/
├── tests/
│   └── test_backend.py
├── build.sh                     # Render build script (installs deps + static ffmpeg)
├── render.yaml                  # Render Blueprint configuration
├── requirements.txt
├── .env.example
├── start.bat
└── start.sh
```

---

## Running Tests

```bash
pytest tests/test_backend.py -v
```
