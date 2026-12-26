#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
exec .venv/bin/uvicorn app.main:app \
  --host "${NEPSE_HOST:-0.0.0.0}" \
  --port "${NEPSE_PORT:-8000}" \
  --proxy-headers \
  --forwarded-allow-ips "${NEPSE_FORWARDED_ALLOW_IPS:-*}"
