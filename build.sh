#!/usr/bin/env bash
# Builds a standalone executable (no Python needed to run it): dist/clear_caches
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUILD_VENV="$SCRIPT_DIR/.build-venv"
APP_NAME="clear_caches"

cd "$SCRIPT_DIR"

if [[ ! -x "$BUILD_VENV/bin/python" ]]; then
    python3 -m venv "$BUILD_VENV"
fi

"$BUILD_VENV/bin/python" -m pip install --upgrade pip
"$BUILD_VENV/bin/python" -m pip install --upgrade pyinstaller

# The build options (one file, console, name) are in the spec file.
"$BUILD_VENV/bin/python" -m PyInstaller --clean --noconfirm "$APP_NAME.spec"

echo
echo "✅ Built: $SCRIPT_DIR/dist/$APP_NAME"
