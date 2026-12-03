#!/bin/zsh
set -e
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$APP_DIR"
if [[ "$(uname -s)" != Darwin ]]; then echo "ClipZura requires macOS."; exit 1; fi
if ! command -v python3 >/dev/null; then echo "Install Python 3.9 or newer."; exit 1; fi
if ! command -v ffmpeg >/dev/null; then
  if command -v brew >/dev/null; then brew install ffmpeg
  else echo "Install Homebrew from brew.sh, then run: brew install ffmpeg"; exit 1; fi
fi
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
if [ ! -f automation-config.json ]; then cp automation-config.example.json automation-config.json; fi
mkdir -p jobs
echo "Setup complete. Run start.command. The Whisper caption model downloads on first use."
echo "For TikTok automation, set your chat ID and handle in automation-config.json."
