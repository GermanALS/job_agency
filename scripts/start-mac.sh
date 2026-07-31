#!/usr/bin/env bash
# Starts the FastAPI backend and the Gradio test UI as background processes.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
BACKEND_DIR="$ROOT_DIR/backend"
PID_DIR="$SCRIPT_DIR/.pids"
mkdir -p "$PID_DIR"

start_service() {
    local name="$1"
    shift
    local pid_file="$PID_DIR/$name.pid"
    if [ -f "$pid_file" ] && kill -0 "$(cat "$pid_file")" 2>/dev/null; then
        echo "$name already running (PID $(cat "$pid_file"))"
        return
    fi
    echo "Starting $name..."
    nohup "$@" > "$PID_DIR/$name.log" 2>&1 &
    echo $! > "$pid_file"
}

echo "Installing dependencies..."
uv sync --project "$BACKEND_DIR"

start_service backend uv run --project "$BACKEND_DIR" uvicorn job_agency.main:app --host 0.0.0.0 --port 8000
sleep 2
start_service gradio uv run --project "$BACKEND_DIR" job-agency-ui

echo "Backend:   http://localhost:8000"
echo "Gradio UI: http://localhost:7860"
