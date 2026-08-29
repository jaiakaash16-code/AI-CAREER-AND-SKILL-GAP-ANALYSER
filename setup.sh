#!/usr/bin/env bash
set -euo pipefail
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
mkdir -p data/documents
python scripts/test_embeddings.py
printf '\nSetup complete. Start with: uvicorn backend.api:app --reload --port 8001\n'
