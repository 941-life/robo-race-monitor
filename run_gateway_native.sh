#!/usr/bin/env bash
set -eo pipefail
cd "$(dirname "$0")"
set -a
source .env
set +a
source /opt/ros/noetic/setup.bash
source "${ROS_WORKSPACE_SETUP:?Set ROS_WORKSPACE_SETUP in .env}"
export GATEWAY_HOST=127.0.0.1
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export RECORDINGS_DIR="${RECORDINGS_DIR:-$PWD/recordings}"
mkdir -p "$RECORDINGS_DIR"
exec .venv/bin/python -m uvicorn gateway.main:app \
  --host 127.0.0.1 --port 8000 --workers 1 \
  --ws-ping-interval 10 --ws-ping-timeout 10 --ws-max-queue 2 \
  --ws-max-size 4096 --timeout-keep-alive 5 --no-access-log
