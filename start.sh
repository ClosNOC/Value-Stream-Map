#!/bin/sh
# Starts Value stream maps on macOS and Linux.
set -eu
cd "$(dirname "$0")"
if ! command -v uv >/dev/null 2>&1; then
  echo "One helper program is missing: uv. Install it from https://docs.astral.sh/uv/ and start again."
  exit 1
fi
if [ ! -f frontend/dist/index.html ]; then
  if ! command -v npm >/dev/null 2>&1; then
    echo "This copy holds the source code only. Download the ready-made zip from the Releases page, or install Node.js 24."
    exit 1
  fi
  (cd frontend && npm ci --ignore-scripts --no-audit --no-fund && npm run build)
fi
(cd backend && uv sync --frozen --no-dev --extra mcp --no-install-project --quiet)
PYTHONPATH="$PWD/backend/src" exec backend/.venv/bin/python -m vsm.launch "$@"
