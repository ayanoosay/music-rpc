#!/bin/bash
# Builds "Music RPC.app" into ./dist
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements-dev.txt
# Optional: enables the glass window effect. The app still works without it.
pip install -q --only-binary=:all: -r requirements-glass.txt || echo "Note: glass effect package not installed (optional), continuing."
python tools/make_icon.py
pyinstaller --noconfirm MusicRPC.spec
echo ""
echo "Done: dist/Music RPC.app"
