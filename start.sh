#!/usr/bin/env bash
# Starts the VelvetVoice OpenAI-compatible speech server using settings from .env
set -euo pipefail
cd "$(dirname "$0")"
if [ -f .env ]; then set -a; source .env; set +a; fi
VENV="${VELVET_VENV:-./venv}"
exec "$VENV/bin/python" -m uvicorn server:app \
  --host "${VELVET_HOST:-127.0.0.1}" --port "${VELVET_PORT:-8890}"
