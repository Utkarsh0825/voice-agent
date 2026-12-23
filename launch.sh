#!/bin/bash
# Usage: launch.sh signalai|station [stop]   — used by the Desktop apps.
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
P="$HOME"
case "$1" in
  signalai) DIR="$P/SignalAi"; URL=http://127.0.0.1:5173 ;;
  station)  DIR="$P/StationAgentTrainer"; URL=http://127.0.0.1:8100 ;;
  *) echo "usage: launch.sh signalai|station [stop]"; exit 1 ;;
esac
cd "$DIR" || exit 1
[ "$2" = "stop" ] && exec ./scripts/stop.sh
mkdir -p run
./scripts/start.sh > run/launch.log 2>&1 || { tail -8 run/launch.log; exit 1; }
if [ "$1" = "signalai" ]; then   # load the models now so the first question is quick
  for m in embeddings reranker llm; do
    curl -s -f -m 600 --noproxy '*' -X POST "http://127.0.0.1:8000/api/models/$m/load" >> run/launch.log 2>&1 \
      || { echo "Could not load the $m model. See $DIR/run/launch.log"; exit 1; }
  done
fi
for i in $(seq 1 120); do curl -s -f --noproxy '*' "$URL" >/dev/null 2>&1 && break; sleep 0.5; done
curl -s -f --noproxy '*' "$URL" >/dev/null 2>&1 || { echo "The app did not answer. See $DIR/run/launch.log"; exit 1; }
open "$URL"
