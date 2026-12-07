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

echo "Render build complete."
