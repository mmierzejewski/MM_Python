#!/usr/bin/env bash
# Builds a standalone executable (no Python needed to run it): dist/torrent-downloader
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_VENV="$SCRIPT_DIR/.build-venv"
APP_NAME="torrent-downloader"

cd "$SCRIPT_DIR"

if [[ ! -x "$BUILD_VENV/bin/python" ]]; then
    python3 -m venv "$BUILD_VENV"
fi

"$BUILD_VENV/bin/python" -m pip install --upgrade pip
"$BUILD_VENV/bin/python" -m pip install --upgrade -r requirements.txt pyinstaller

"$BUILD_VENV/bin/python" -m PyInstaller \
    --onefile \
    --console \
    --clean \
    --noconfirm \
    --name "$APP_NAME" \
    torrent_downloader.py

echo
echo "✅ Built: $SCRIPT_DIR/dist/$APP_NAME"
