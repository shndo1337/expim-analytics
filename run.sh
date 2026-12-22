#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"

if command -v uv >/dev/null 2>&1; then
    [[ -x .venv/bin/python ]] || uv venv .venv
    uv pip install --python .venv/bin/python -r requirements.txt
else
    [[ -x .venv/bin/python ]] || python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
fi

exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-8000}"
