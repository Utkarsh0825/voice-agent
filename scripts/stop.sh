#!/usr/bin/env bash
# Stop the app and clear everything from this run (conversations live only in memory; logs are removed).
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
if [ -f run/app.pid ]; then kill "$(cat run/app.pid)" 2>/dev/null; sleep 1; kill -9 "$(cat run/app.pid)" 2>/dev/null; rm -f run/app.pid; fi
pkill -f "whisper-server.*--port 8179" 2>/dev/null || true
rm -f data/app.log data/whisper.log run/launch.log
rm -rf data/sessions
echo "Station Agent Trainer stopped."
