#!/bin/zsh
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export PATH="$APP_DIR/.venv/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
PYTHON="$APP_DIR/.venv/bin/python"
if [ ! -x "$PYTHON" ]; then PYTHON="$APP_DIR/../.video-tools/bin/python"; fi
if [ ! -x "$PYTHON" ]; then echo "Run setup.command first."; exit 1; fi
if [ ! -x "$APP_DIR/town-renderer" ] || [ "$APP_DIR/town_renderer.swift" -nt "$APP_DIR/town-renderer" ]; then
  echo "Preparing the local 3D story renderer…"
  /usr/bin/swiftc -O -module-cache-path "$APP_DIR/.swift-cache" "$APP_DIR/town_renderer.swift" -o "$APP_DIR/town-renderer"
fi
"$PYTHON" "$APP_DIR/app.py"
