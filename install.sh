#!/usr/bin/env bash
# Install cutter into ~/.local/share/cutter/venv and link it as ~/.local/bin/cutter.
#
#   ./install.sh                 regular (copied) install - re-run to update
#   CUTTER_EDITABLE=1 ./install.sh   editable install for development
#
# Requires: uv, ffmpeg, and (for PGS OCR) the Xcode command line tools (swiftc).
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
data="${CUTTER_HOME:-$HOME/.local/share/cutter}"
bin="${CUTTER_BIN:-$HOME/.local/bin}"
python="${CUTTER_PYTHON:-3.11}"

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: '$1' is required ($2)" >&2; exit 1; }; }
need uv "https://docs.astral.sh/uv/"
need ffmpeg "brew install ffmpeg"

mkdir -p "$data" "$bin"

if [ ! -x "$data/venv/bin/python" ]; then
  echo "→ creating venv ($python)"
  uv venv "$data/venv" --python "$python"
fi

echo "→ installing cutter + UVR extra"
if [ "${CUTTER_EDITABLE:-0}" = "1" ]; then
  uv pip install --python "$data/venv/bin/python" --reinstall-package cutter -e "${repo}[uvr]"
else
  uv pip install --python "$data/venv/bin/python" --reinstall-package cutter "${repo}[uvr]"
fi

if command -v swiftc >/dev/null 2>&1; then
  echo "→ building the Vision OCR helper"
  swiftc -O "$repo/swift/vision_ocr.swift" -o "$data/vision_ocr"
else
  echo "warning: swiftc not found - PGS subtitle OCR will be unavailable" >&2
fi

ln -sf "$data/venv/bin/cutter" "$bin/cutter"
echo "✔ installed: $bin/cutter"
