#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if ! command -v python3 >/dev/null; then
  echo "Please install Python 3.10+ before launching JARVIS 2.0."
  exit 1
fi
if [ ! -d .venv ]; then python3 -m venv .venv; fi
source .venv/bin/activate
python -c "import fastapi,uvicorn,reportlab,pymongo,dotenv" >/dev/null 2>&1 || python -m pip install -r requirements.txt
if [ ! -f frontend/dist/index.html ]; then
  if ! command -v npm >/dev/null; then echo "Install Node.js 20+ or use the included production build."; exit 1; fi
  (cd frontend && npm ci && npm run build)
fi
echo "JARVIS 2.0 is launching at http://127.0.0.1:8000"
exec python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
