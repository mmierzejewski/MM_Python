#!/usr/bin/env bash
# Starts the standalone build (dist/torrent-downloader) - double-click in Finder or run ./run.command
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$SCRIPT_DIR/dist/torrent-downloader"

# Without arguments (double-click) the project dir is the default output directory.
# With arguments the current directory stays, so relative paths to .torrent files work.
if [[ $# -eq 0 ]]; then
    cd "$SCRIPT_DIR"
fi

if [[ ! -x "$APP" ]]; then
    echo "❌ Program not found: $APP"
    echo "   Build it first: ./build.sh"
    read -r -p "Press Enter to close..."
    exit 1
fi

if ! command -v aria2c >/dev/null 2>&1; then
    echo "⚠️  aria2c was not found. Install it: brew install aria2"
fi

"$APP" "$@"
exit_code=$?

echo
read -r -p "Press Enter to close..."
exit "$exit_code"
