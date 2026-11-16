#!/usr/bin/env bash
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
if [ -f run/app.pid ]; then kill "$(cat run/app.pid)" 2>/dev/null; sleep 1; kill -9 "$(cat run/app.pid)" 2>/dev/null; rm -f run/app.pid; fi
pkill -f "whisper-server.*--port 8179" 2>/dev/null || true
echo "Station Agent Trainer stopped."
