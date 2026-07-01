#!/usr/bin/env bash
# One-click launcher for the GPSC Underground Cable System app.
# Creates the virtual environment and installs dependencies on first run,
# then starts Streamlit. Just run:  ./start.sh

set -e
cd "$(dirname "$0")"

VENV=".venv"
APP="code/UG.py"

# Install if the venv is missing or requirements changed
if [ ! -f "$VENV/bin/streamlit" ]; then
  echo ">>> Setting up environment (first run — takes ~1 min)..."
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install --upgrade pip -q
  "$VENV/bin/pip" install -r code/requirements.txt -q
  echo ">>> Environment ready."
fi

# Copy .env template if the user hasn't created one yet
if [ ! -f code/.env ]; then
  cp code/.env.example code/.env
  echo ">>> Created code/.env — fill in your DB credentials to use live data."
fi

echo ">>> Starting app — open http://localhost:8501 in your browser."
"$VENV/bin/streamlit" run "$APP"
