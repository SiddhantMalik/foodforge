#!/usr/bin/env bash
# FoodForge: install (if needed), seed the Relate graph (if empty), run API + web.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"

cd "$ROOT/backend"
[ -d .venv ] || python3 -m venv .venv
.venv/bin/pip install -q -r requirements.txt   # quick no-op when already up to date
# reseed when the store is missing or the seed data changed since it was built (e.g. after git pull)
SEED_VERSION="$(cat app/seed_data.py app/staples.py app/extended_layer.py data/datasets/*.json | md5sum | cut -d' ' -f1)"
if [ ! -e data/foodforge.rl ] || [ "$(cat data/.seed_version 2>/dev/null)" != "$SEED_VERSION" ]; then
  echo "Seeding the Relate graph (seed data changed or store missing; saved dishes are reset) ..."
  .venv/bin/python scripts/seed_graph.py --reset
  echo "$SEED_VERSION" > data/.seed_version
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
