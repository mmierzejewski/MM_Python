#!/usr/bin/env bash
# Starts the standalone build (dist/yt-dlp-downloader) - double-click in Finder or run ./run.command
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$SCRIPT_DIR/dist/yt-dlp-downloader"

# Project dir as cwd, so cookies.txt here is found and is the default output directory.
cd "$SCRIPT_DIR"

if [[ ! -x "$APP" ]]; then
    echo "❌ Program not found: $APP"
    echo "   Build it first: ./build.sh"
    read -r -p "Press Enter to close..."
    exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "⚠️  ffmpeg was not found. Install it: brew install ffmpeg"
fi

"$APP" "$@"
exit_code=$?

echo
read -r -p "Press Enter to close..."
exit "$exit_code"
