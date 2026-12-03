#!/bin/zsh
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON="$APP_DIR/../.video-tools/bin/python"
if [ ! -x "$PYTHON" ]; then
  osascript -e 'display dialog "ClipZura could not find its local video tools in the parent folder." buttons {"OK"} with icon caution'
  exit 1
fi
if [ ! -x "$APP_DIR/town-renderer" ] || [ "$APP_DIR/town_renderer.swift" -nt "$APP_DIR/town-renderer" ]; then
  echo "Preparing the local 3D story renderer…"
  /usr/bin/swiftc -O -module-cache-path "$APP_DIR/.swift-cache" "$APP_DIR/town_renderer.swift" -o "$APP_DIR/town-renderer"
fi
"$PYTHON" -S -c 'import sys,runpy; from pathlib import Path; app=Path(sys.argv[1]); sys.path.insert(0,str(app.parent/".video-tools"/"lib"/"python3.9"/"site-packages")); runpy.run_path(str(app/"app.py"),run_name="__main__")' "$APP_DIR"
