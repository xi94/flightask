#!/usr/bin/env bash
# Runs FlightAsk on http://localhost:5000 with the keys from SSM Parameter Store
# (the same keys the server uses). Needs: aws login, and scripts/set-secrets.sh run once.
set -euo pipefail
cd "$(dirname "$0")/.."

VENV="${VENV:-$HOME/.venvs/flightask}"
if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q -r requirements.txt pytest
fi

eval "$(aws configure export-credentials --format env)"
export AWS_REGION="${AWS_REGION:-eu-north-1}"
export AI_PROVIDER="${AI_PROVIDER:-gemini}"
export GEMINI_API_KEY_PARAM=/flightask/gemini-api-key
export SWEDAVIA_API_KEY_PARAM=/flightask/swedavia-api-key

echo "Open http://localhost:5000 – stop with Ctrl+C"
"$VENV/bin/flask" --app app.main run --port 5000
