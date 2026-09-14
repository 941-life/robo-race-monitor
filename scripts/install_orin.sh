#!/usr/bin/env bash
# One-time installation. Never run this while driving.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
if [[ $EUID -eq 0 ]]; then echo 'Run as the ROS user, not root.' >&2; exit 1; fi
ORIGIN=${1:-}
if [[ ! "$ORIGIN" =~ ^https://[A-Za-z0-9.-]+(:[0-9]+)?$ ]]; then
  echo 'Usage: bash scripts/install_orin.sh https://YOUR-PROJECT.vercel.app' >&2; exit 1
fi
test -f /opt/ros/noetic/setup.bash || { echo 'ROS Noetic is required.' >&2; exit 1; }
SETUP=${ROS_WORKSPACE_SETUP:-$HOME/catkin_ws/devel/setup.bash}
test -f "$SETUP" || { echo "Missing catkin setup: $SETUP" >&2; exit 1; }
command -v tailscale >/dev/null || { echo 'Install and sign in to Tailscale on this Orin first.' >&2; exit 1; }
sudo apt-get update
sudo apt-get install -y python3-venv python3-pip python3-numpy python3-opencv ros-noetic-tf2-ros
python3 -m venv --system-site-packages .venv
PIP_CONFIG_FILE=/dev/null PIP_EXTRA_INDEX_URL= .venv/bin/python -m pip install --index-url https://pypi.org/simple --only-binary=:all: -r requirements.txt
if [[ ! -f .env ]]; then
  umask 077
  TOKEN=$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')
  printf 'ROS_WORKSPACE_SETUP="%s"\nROS_MASTER_URI=http://127.0.0.1:11311\nALLOWED_ORIGINS=%s\nGATEWAY_TOKEN=%s\nMAP_FRAME=map\nLIDAR_TRANSFORM_SOURCE=planner_params\nLIDAR_PARAM_PREFIX=/modular_lattice_planner_v1/perception\nLIDAR_FRAME=velodyne\nCAMERA_SOURCE=ipc\nCAMERA_TOPIC=camera/top\nCAMERA_ENDPOINT=ipc:///tmp/morai_udp_bridge.ipc\n' "$SETUP" "$ORIGIN" "$TOKEN" > .env
else
  echo 'Preserving existing .env. Confirm ALLOWED_ORIGINS includes your Vercel URL.'
fi
# Verify custom messages in exactly the environment used by the service.
set +u
source /opt/ros/noetic/setup.bash
source "$SETUP"
set -u
.venv/bin/python -c 'import rospy, tf2_ros, cv2, zmq; from gadis_perception_msgs.msg import ObjectArray; from morai_msgs.msg import CtrlCmd'
sudo tee /etc/systemd/system/robo-monitor.service >/dev/null <<EOF
[Unit]
Description=GADIS read-only ROS monitoring gateway
After=network-online.target tailscaled.service
Wants=network-online.target tailscaled.service
StartLimitIntervalSec=0

[Service]
Type=notify
User=$(id -un)
WorkingDirectory="$ROOT"
ExecStart=/usr/bin/bash "$ROOT/run_gateway_native.sh"
Restart=always
RestartSec=3
WatchdogSec=15
TimeoutStartSec=30
TimeoutStopSec=15
KillSignal=SIGINT
Nice=10
MemoryMax=1G
NoNewPrivileges=true
UMask=0077
# Do not enable PrivateTmp: the MORAI camera IPC is in /tmp.

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable robo-monitor.service
sudo systemctl restart robo-monitor.service
echo 'Installed. Run: bash run.sh'
echo 'Gateway token is in .env; enter it in the dashboard connection dialog. Do not put it in Vercel NEXT_PUBLIC variables.'
