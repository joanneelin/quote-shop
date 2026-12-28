#!/bin/sh
# Start the web app and its API on this computer only. Ctrl+C stops both.
cd "$(dirname "$0")" || exit 1
QUOTESHOP_IMPORT_LOCAL=1 .venv/bin/uvicorn quoteshop.api:app --host 127.0.0.1 --port 8000 &
trap 'kill $! 2>/dev/null' EXIT INT TERM
(cd web && npm run dev)
