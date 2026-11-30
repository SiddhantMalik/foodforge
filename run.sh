#!/usr/bin/env bash
# FoodForge: install (if needed), seed the Relate graph (if empty), run API + web.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT/backend"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt   # quick no-op when already up to date
if [ ! -e data/foodforge.rl ]; then
  .venv/bin/python scripts/seed_graph.py --reset
fi

cd "$ROOT/frontend"
[ -d node_modules ] || npm install

cd "$ROOT/backend"
.venv/bin/uvicorn app.api:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT

cd "$ROOT/frontend"
echo "FoodForge → http://localhost:5173  (API on :8000)"
npm run dev -- --port 5173
