#!/bin/bash

# Exit immediately if a command exits with a non-zero status
set -e

echo "===================================================="
echo " Starting Store Intelligence CCTV Batch Processing"
echo "===================================================="

# 1. Activate the virtual environment
if [ -d ".venv" ]; then
    echo "[1/4] Activating virtual environment (.venv)..."
    # Support Git Bash/MSYS2 path translation
    source .venv/Scripts/activate
else
    echo "[-] Error: .venv directory not found. Please set up python environment first."
    exit 1
fi

# 2. Spin up FastAPI backend if not already active
if netstat -ano | grep 8000 >/dev/null 2>&1 || curl -s http://localhost:8000/health >/dev/null 2>&1; then
    echo "[2/4] FastAPI backend is already running on port 8000."
    BACKEND_WAS_RUNNING=true
else
    echo "[2/4] Starting FastAPI backend server in the background..."
    python -m app.main > backend.log 2>&1 &
    BACKEND_PID=$!
    BACKEND_WAS_RUNNING=false

    # Wait for the database connection and endpoint to be online
    echo "      Waiting for database health checkpoint to clear..."
    until curl -s -o /dev/null -w "%{http_code}" -H "X-API-Key: 081b2616e4ef414383c077b94ae9c969" http://localhost:8000/health | grep 200 >/dev/null; do
        sleep 1
    done
    echo "      FastAPI backend server is online and healthy!"
fi

# 3. Process video clips and ingest events
echo "[3/4] Running sequential computer vision footage processing..."
python process_all_footages.py

# 4. Clean up background server process if we started it
if [ "$BACKEND_WAS_RUNNING" = false ]; then
    echo "[4/4] Stopping background FastAPI server (PID: $BACKEND_PID)..."
    # On Windows under Git Bash, taskkill is used to cleanly terminate background processes
    if command -v taskkill >/dev/null 2>&1; then
        taskkill //F //PID $BACKEND_PID >/dev/null 2>&1 || kill -9 $BACKEND_PID >/dev/null 2>&1
    else
        kill $BACKEND_PID || kill -9 $BACKEND_PID
    fi
    rm -f backend.log
else
    echo "[4/4] Leaving FastAPI server running on port 8000."
fi

echo "===================================================="
echo " Batch CCTV processing completed successfully!"
echo "===================================================="
