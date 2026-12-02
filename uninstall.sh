#!/usr/bin/env bash
# Uninstall cutter from ~/.local/bin/cutter and ~/.local/share/cutter.
#
#   ./uninstall.sh                remove symlink, venv, and OCR helper (keep cached models)
#   ./uninstall.sh --purge        also remove cached UVR models and run history
set -euo pipefail

data="${CUTTER_HOME:-$HOME/.local/share/cutter}"
bin="${CUTTER_BIN:-$HOME/.local/bin}"
purge="${1:-}"

rm -f "$bin/cutter"

if [ "$purge" = "--purge" ]; then
  rm -rf "$data"
  echo "Removed $bin/cutter and $data"
else
  rm -rf "$data/venv" "$data/vision_ocr"
  echo "Removed $bin/cutter, $data/venv, and $data/vision_ocr (cached models/history kept in $data; pass --purge to remove everything)"
fi
