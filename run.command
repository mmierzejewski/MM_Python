#!/usr/bin/env bash
# Starts the standalone build (dist/clear_caches) - double-click in Finder or run ./run.command
# Without --yes the program shows what it found and asks before removing anything.
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$SCRIPT_DIR/dist/clear_caches"

if [[ ! -x "$APP" ]]; then
    echo "❌ Program not found: $APP"
    echo "   Build it first: ./build.sh"
    read -r -p "Press Enter to close..."
    exit 1
fi

"$APP" "$@"
exit_code=$?

echo
read -r -p "Press Enter to close..."
exit "$exit_code"
