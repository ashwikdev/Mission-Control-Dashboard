#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="$PROJECT_DIR/.venv/bin/python"

if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Missing .venv. Run: python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt" >&2
  exit 1
fi

if [[ ! -d "$PROJECT_DIR/frontend/node_modules" ]]; then
  echo "Missing frontend dependencies. Run: cd frontend && npm ci" >&2
  exit 1
fi

if [[ ! -f "$PROJECT_DIR/secrets_local.py" ]]; then
  echo "Missing secrets_local.py. Copy secrets_local.example.py and add local credentials." >&2
  exit 1
fi

cleanup() {
  trap - EXIT INT TERM
  for process_id in "${FRONTEND_PID:-}" "${BACKEND_PID:-}" "${AI_WORKER_PID:-}"; do
    if [[ -n "$process_id" ]]; then
      kill "$process_id" 2>/dev/null || true
    fi
  done
  wait "${FRONTEND_PID:-}" "${BACKEND_PID:-}" "${AI_WORKER_PID:-}" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

cd "$PROJECT_DIR"
"$PYTHON_BIN" -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000 &
BACKEND_PID=$!

if "$PYTHON_BIN" -c "from backend.config import AI_ENABLED; raise SystemExit(0 if AI_ENABLED else 1)"; then
  (
    while true; do
      "$PYTHON_BIN" -m backend.workers.ai_analysis_worker || true
      sleep 2
    done
  ) &
  AI_WORKER_PID=$!
fi

cd "$PROJECT_DIR/frontend"
node "$PROJECT_DIR/frontend/node_modules/vite/bin/vite.js" --host 127.0.0.1 &
FRONTEND_PID=$!

wait -n "$BACKEND_PID" "$FRONTEND_PID"
