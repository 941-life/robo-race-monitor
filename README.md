# Robo Race Monitor

Read-only ROS telemetry for the original race stack. The monitor never publishes control
commands and the vehicle continues operating if the dashboard or network is unavailable.
Vercel serves the static UI; the operator browser connects to the vehicle gateway through
Tailscale. ROS remains on the vehicle network.

## Vehicle installation

Source the catkin workspace that publishes the existing monitor topics. Tailscale must be
installed and signed in on the vehicle computer.

```bash
cd ~/robo-race-monitor
bash scripts/install_orin.sh https://YOUR-PROJECT.vercel.app
bash run.sh
```

The installer requires sudo and internet access. It creates a systemd service, generates a
private gateway token in `.env`, and preserves an existing `.env`. Normal `run.sh` does not
install or build packages.

Deploy `ui` to Vercel (`npm ci`, `npm run build`, output `out`). In the dashboard connection
dialog enter the HTTPS address printed by `run.sh` and `GATEWAY_TOKEN` from the vehicle's
`.env`. The endpoint is stored locally and the token remains in browser session storage.
Do not put gateway tokens in `NEXT_PUBLIC_*` variables.

The Vercel production origin must match `ALLOWED_ORIGINS`. Add additional allowed origins as
comma-separated values in `.env`, then restart the service.

```bash
sudo systemctl restart robo-monitor
journalctl -u robo-monitor -f
tailscale status
tailscale ping VEHICLE-NAME
```

## Original ROS contract

`gateway/topics.py` is the single subscription catalog. These topic names are intentionally
kept compatible with the original competition stack:

- Control: `/cross_track_error`, `/steer_deg`, `/target_vel`, `/current_vel_print`,
  `/curvature`, `/heading_error`, `/rmse`, `/penalty`
- Decision: `/region`, `/decision`, `/monitoring/gpp/region`,
  `/monitoring/gpp/decision`, `/monitoring/gpp/estop_decision`, current/selected path
- GPP flags and status: `/monitoring/gpp/*`
- Obstacles: the original role and `geometry_msgs/Point` topics under `/monitoring/gpp/*`
- Pose and paths: `/gps_utm_odom`, `/global_path1`, `/global_path2`, `/local_path1`,
  `/local_path2`, `/selected_path`
- Camera: `/traffic_cam/image_raw`

The gateway does not subscribe to the separate Ministry competition's `/highway/*`,
`/objects`, `/lqr_debug/*`, `/ctrl_cmd`, or `/odometry/filtered` topics.
Coordinates and `frame_id` are forwarded as published; the monitor does not transform or
reinterpret them. Paths are decimated to at most 300 display points without changing the ROS
path. Camera frames are reduced to a maximum 640-pixel dimension, JPEG quality 60, and 5 fps.
No browser viewer means no camera encoding work.

## Reliable transport

The WebSocket sends protocol-v2 batches at 5 Hz. It keeps only the latest value per topic,
does not build an unbounded queue, disconnects stalled clients after a send deadline, and
sends a complete snapshot after reconnection. Static path/config values are not repeatedly
transmitted when unchanged. Missing or stale live values are hidden instead of being shown as
current.

Gateway access requires the generated token and an allowed browser origin. systemd starts the
gateway at boot, restarts failures, and uses a watchdog. Starting before `roscore` is valid:
the ROS worker waits and reports not-ready until the master appears.

CSV recording remains local and is sampled at catalog rates. Files flush once per second and
when recording stops. Use `rosbag` separately when lossless raw replay is required.

## Verification

```bash
python -m unittest discover -s tests -v
cd ui
npm ci
npm run build
```

`npm run mock` serves a test-only protocol-v2 source at `http://127.0.0.1:8088`. Final ROS,
camera, systemd, Tailscale, and long-duration resource checks must run on the vehicle computer.
