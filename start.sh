#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Edit .env to set a strong JWT_SECRET and passwords."
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[WARNING] ffmpeg not found on PATH. Video/audio merging will fail until ffmpeg is installed."
fi

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python"
fi

if [ ! -x "venv/bin/python" ]; then
  echo "Creating Python virtual environment..."
  "$PYTHON_BIN" -m venv venv
  echo "Installing Python dependencies..."
  venv/bin/python -m pip install --upgrade pip
  venv/bin/python -m pip install -r requirements.txt
fi

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8765}"

echo "Starting GrabIt server on http://${HOST}:${PORT} ..."
exec venv/bin/python -m uvicorn backend.main:app --host "$HOST" --port "$PORT"
