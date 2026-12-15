#!/usr/bin/env bash
# JourneyGuard AI: one-command start (macOS / Linux / Git Bash). Runs fully locally, no cloud.
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
python -m pip install -q -r "$ROOT/backend/requirements.txt"
if [ ! -f "$ROOT/frontend/dist/index.html" ]; then (cd "$ROOT/frontend" && npm install --no-audit --no-fund && npm run build); fi
echo "Starting JourneyGuard AI at http://127.0.0.1:8000  (Ctrl+C to stop)"
cd "$ROOT/backend" && python -m uvicorn app.main:app --port 8000
