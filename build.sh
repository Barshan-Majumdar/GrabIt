#!/usr/bin/env bash
set -euo pipefail

python -m pip install --upgrade pip
pip install -r requirements.txt

mkdir -p bin

if [ ! -x "bin/ffmpeg" ] || [ ! -x "bin/ffprobe" ]; then
  echo "Downloading static Linux ffmpeg/ffprobe for Render..."
  TMP_DIR="$(mktemp -d)"
  if curl -fsSL --retry 3 "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz" -o "${TMP_DIR}/ffmpeg.tar.xz"; then
    tar -xJf "${TMP_DIR}/ffmpeg.tar.xz" -C "${TMP_DIR}"
    cp "${TMP_DIR}"/ffmpeg-*-amd64-static/ffmpeg bin/ffmpeg
    cp "${TMP_DIR}"/ffmpeg-*-amd64-static/ffprobe bin/ffprobe
  else
    echo "Primary mirror failed; falling back to BtbN static build..."
    curl -fsSL --retry 3 "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz" -o "${TMP_DIR}/ffmpeg.tar.xz"
    tar -xJf "${TMP_DIR}/ffmpeg.tar.xz" -C "${TMP_DIR}"
    cp "${TMP_DIR}"/ffmpeg-*/bin/ffmpeg bin/ffmpeg
    cp "${TMP_DIR}"/ffmpeg-*/bin/ffprobe bin/ffprobe
  fi
  chmod +x bin/ffmpeg bin/ffprobe
  rm -rf "${TMP_DIR}"
fi

if [ ! -x "bin/deno" ]; then
  echo "Downloading static Linux deno for Render (yt-dlp JS runtime)..."
  TMP_DENO="$(mktemp -d)"
  if curl -fsSL --retry 3 "https://github.com/denoland/deno/releases/latest/download/deno-x86_64-unknown-linux-gnu.zip" -o "${TMP_DENO}/deno.zip"; then
    python -c "import zipfile, sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "${TMP_DENO}/deno.zip" "${TMP_DENO}"
    cp "${TMP_DENO}/deno" bin/deno
    chmod +x bin/deno
  else
    echo "Warning: failed to download deno; yt-dlp will fall back to any available runtime."
  fi
  rm -rf "${TMP_DENO}"
fi

echo "Render build complete."
