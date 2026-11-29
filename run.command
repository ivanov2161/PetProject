#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

WAS_RUNNING=0
if "$PROJECT_DIR/run.sh" status >/dev/null 2>&1 && [[ "$("$PROJECT_DIR/run.sh" status)" == *"запущен"* ]]; then
    WAS_RUNNING=1
fi

"$PROJECT_DIR/run.sh" toggle

if [[ "$WAS_RUNNING" -eq 0 && "$(uname -s)" == "Darwin" ]] && command -v open >/dev/null 2>&1; then
    open "http://$HOST:$PORT"
fi
