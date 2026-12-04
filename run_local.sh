#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -x "venv/bin/python" ]; then
    printf '%s\n' 'Create the virtual environment first:'
    printf '%s\n' '  python3 -m venv venv'
    printf '%s\n' '  venv/bin/pip install -r requirements.txt'
    printf '%s\n' '  venv/bin/python -m spacy download en_core_web_sm'
    exit 1
fi

export DEMO_MODE="${DEMO_MODE:-true}"
printf 'Starting the gateway at http://localhost:8000 (DEMO_MODE=%s)\n' "$DEMO_MODE"
exec venv/bin/python -m gateway.server
