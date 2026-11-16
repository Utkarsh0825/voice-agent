#!/usr/bin/env bash
# Start Station Agent Trainer → http://127.0.0.1:8100
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"; mkdir -p run data
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
if [ -f run/app.pid ] && kill -0 "$(cat run/app.pid)" 2>/dev/null; then echo "Already running → http://127.0.0.1:8100"; exit 0; fi
if [ ! -f frontend/dist/index.html ] || [ -n "$(find frontend/src -newer frontend/dist/index.html -print -quit)" ]; then
  echo "Building UI…"; (cd frontend && npm run build --silent >/dev/null); fi
nohup .venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8100 --log-level warning \
  > data/app.log 2>&1 < /dev/null &
echo $! > run/app.pid
for i in $(seq 1 60); do curl -s --noproxy '*' http://127.0.0.1:8100/api/meta >/dev/null 2>&1 && break; sleep 0.5; done
echo "Station Agent Trainer → http://127.0.0.1:8100   (models warm up in ~15 s; stop with scripts/stop.sh)"
[ "${1:-}" = "--open" ] && open http://127.0.0.1:8100 || true
