#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if command -v docker >/dev/null 2>&1; then
  docker compose up -d redis 2>/dev/null || true
fi

python -m api.services.studio_db migrate

if [ ! -f assets/head/sample_head.glb ]; then
  echo "Generating sample_head.glb …"
  blender -b -P scripts/blender_create_sample_head.py || echo "Skip sample head (no Blender)"
fi

export RUN_WORKER_SYNC="${RUN_WORKER_SYNC:-true}"
uvicorn api.main:app --reload --host 0.0.0.0 --port 8000 &
API_PID=$!

(cd web && npm run dev) &
WEB_PID=$!

echo "Avatar Studio → http://localhost:5173/studio"
echo "API + WS + Hooks → http://127.0.0.1:8000"
wait $API_PID $WEB_PID
