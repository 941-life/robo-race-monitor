# GADIS Monitor: src_0903 / Orin

Read-only ROS telemetry. No control publisher and no dependency from driving to the dashboard.
Vercel serves the static UI; the operator browser connects directly through Tailscale to the Orin.
Both devices must be signed in to the allowed tailnet. ROS traffic stays on the vehicle network.

## First installation (vehicle parked)

Build/source the existing catkin workspace, including `gadis_perception_msgs` and `morai_msgs`.
Tailscale must be installed/signed in on the Orin. Enable MagicDNS/HTTPS and grant operators
access to the Orin TCP 443 port in the tailnet policy. Do not expose ROS master publicly.

```bash
cd ~/robo-race-monitor
bash scripts/install_orin.sh https://YOUR-PROJECT.vercel.app
bash run.sh
```

Install requires sudo, internet and disk space. Normal `run.sh` never installs/builds anything.
Stop an older manually launched gateway on port 8000 before installation. Installation
restarts the monitoring service; do it while parked and with recording stopped.
It preserves `.env`, checks for conflicting Tailscale Serve configuration, starts systemd and
checks the local API. The printed URL is the gateway, not an assertion that the remote
browser or all ROS publishers are healthy. Run the nine driving packages separately.

Deploy `ui` to Vercel once (`npm ci`, `npm run build`, output `out`). In the dashboard's
Gateway connection dialog enter the printed HTTPS address and `GATEWAY_TOKEN` from the
vehicle's `.env`. Endpoint is saved locally; token is stored only for that browser tab session.
Existing tabs reconnect after service/network recovery. A new session must enter the token.
Remove old `NEXT_PUBLIC_GATEWAY_TOKEN`, `NEXT_PUBLIC_WS_URL`, `NEXT_PUBLIC_CAM_URL` settings.
`NEXT_PUBLIC_API_URL` is only an optional default address, not required for runtime changes.
Redeploying the old public secret does not erase it from old builds; rotate that old token.

The Vercel production origin must match `ALLOWED_ORIGINS` exactly. Preview deployments are
not auto-authorized. Add explicit origins separated by commas and restart the service.

```bash
sudo systemctl restart robo-monitor
journalctl -u robo-monitor -f
tailscale status
tailscale ping ORIN-NAME
tailscale netcheck
```

## Data contract

`gateway/topics.py` is the single subscription catalog (name, type, UI rate, TTL).
The websocket sends protocol-v2 `{type: "batch", topics, ages, health}` at 5Hz. Changed topic
values only; freshness and health every batch. Reconnect gets a complete snapshot.
Each client has one sender with a 2s send deadline, no outbound message queue. The shared
store holds one value per catalog topic. Slow clients disconnect and resynchronize.
An application ping/echo bounds round-trip delay without synchronized clocks. Batches
older than a 3s round trip are rejected; displayed ages include the measured round trip.
Unchanged static map geometry is not retransmitted until reconnect.
These are lossy **display** samples, not a lossless flight recorder.

Paths/objects/odometry are sent in `MAP_FRAME` (`map`). TF is looked up at the message stamp;
missing TF invalidates the display topic and appears in diagnostics. No identity/latest-TF
fallback. Verify map->base_link exists in the driving stack. src_0903 keeps LiDAR extrinsics
as planner parameters rather than broadcasting them: default `LIDAR_TRANSFORM_SOURCE=planner_params`
reads `lidar_to_base_x/y/yaw_deg` from `/modular_lattice_planner_v1/perception`, then composes
them with stamped map<-base_link TF inside the monitor only. It never publishes TF.
Missing parameters are an error, never an assumed zero offset. Restart monitor after changing
calibration. Set `LIDAR_TRANSFORM_SOURCE=tf` explicitly for stacks that publish calibrated LiDAR TF.
Up to 300 points per display path (endpoints kept), 64 object centers, 4096 chars per string.
The original ROS path remains untouched. Source `frame_id` and stamp are retained.
Only highway selected path's z means speed; it is removed before geometric transformation.
Object IDs are per-frame detections, not persistent tracks. Sensor health is shown separately.

`/state`: mission; `/highway/region`: highway subregion; `/moving_obs`: behavior command;
`/lattice/decision`: planner diagnostics. `/highway/active` alone is NOT final output ownership.
`/ctrl_cmd` type 1 uses accel/brake; its unused velocity is NOT a target speed. The UI labels
ADAS target separately. LQR's final internal target is not published by this package.
TTC INF is `data: null, nonfinite: "inf"`; missing/stale samples show `--`.

Camera defaults to existing MORAI IPC `ipc:///tmp/morai_udp_bridge.ipc`, topic `camera/top`.
No extra UDP receiver or vendor-package import. 640px maximum dimension, JPEG quality 60,
up to 5fps; latest frame only. No viewers means no JPEG decoding/encoding. Hidden tabs pause
video. Set `CAMERA_SOURCE=off` to disable; no automatic camera-source fallback.

CSV recording is local and continues without viewers, sampled at catalog rates. Files flush
once per second and on stop. It is not a crash-lossless recording; use vehicle-side rosbag
when raw replay is required. Recording does not automatically resume after a process restart.

## Recovery and verification

systemd auto-starts at boot, restarts failed processes, and watchdog-restarts a dead ROS
worker/event loop (15s watchdog + 3s restart). Before roscore, the worker waits and reports
not-ready. Losing/restarting the master rebuilds the gateway through service restart.
Camera failure is isolated and shown without stopping telemetry. No automatic driving action.
The old Docker/Caddy examples are not the Orin production entrypoint.

1. No vehicles: check FSM, current/target lane, selected path alignment and final decision.
2. Verify ego/global/local paths align at both straights and turns; missing TF must show error.
3. Disconnect network for 10s: stale data hides, vehicle/recording continue, snapshot returns.
4. Kill gateway and restart roscore separately: watch service recover and ROS readiness change.
5. Compare video on/off and two clients for 30 minutes; memory must not grow continuously.
6. Disable camera source: telemetry still works. Try wrong token/origin: access must fail.

Local tests: install `requirements-dev.txt`, then `python -m unittest discover -s tests -v`.
Frontend: `cd ui && npm ci && npm run build`. `npm run mock` serves the built UI with an
isolated test-only protocol-v2 source at http://127.0.0.1:8088; it does not access ROS.
Full ROS, camera IPC, systemd and Tailscale verification must run on the actual Orin.
