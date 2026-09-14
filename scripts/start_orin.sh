#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
test -f .env && test -x .venv/bin/python || {
  echo 'Install once: bash scripts/install_orin.sh https://YOUR-PROJECT.vercel.app' >&2; exit 1;
}
set -a
source .env
set +a
test -f /etc/systemd/system/robo-monitor.service || { echo 'Install the systemd service first.' >&2; exit 1; }
DNS=$(tailscale status --json | .venv/bin/python -c '
import json,sys
s=json.load(sys.stdin)
if s.get("BackendState")!="Running": sys.exit("Tailscale is not signed in")
name=s.get("Self",{}).get("DNSName","").rstrip(".")
if not name: sys.exit("No Tailscale DNS name; enable MagicDNS/HTTPS")
print(name)')
export MONITOR_DNS="$DNS"
# Do not replace another application's HTTPS root handler.
tailscale serve status --json | .venv/bin/python -c '
import json,os,sys
s=json.load(sys.stdin)
handlers=s.get("Web",{}).get(os.environ["MONITOR_DNS"]+":443",{}).get("Handlers",{})
if handlers and handlers != {"/":{"Proxy":"http://127.0.0.1:8000"}}:
    sys.exit("An existing Tailscale Serve application uses :443. Review it before assigning this gateway.")'
sudo systemctl start robo-monitor.service
.venv/bin/python - <<'PY'
import json,os,time,urllib.request
for attempt in range(15):
    try:
        req=urllib.request.Request('http://127.0.0.1:8000/api/health',headers={'X-Gateway-Token':os.environ['GATEWAY_TOKEN']})
        with urllib.request.urlopen(req,timeout=2) as response: data=json.load(response)
        if data.get('protocol_version') != 2:
            raise RuntimeError('Port 8000 is not serving the protocol-v2 gateway')
        print('Gateway:', 'https://'+os.environ['MONITOR_DNS'])
        print('ROS:', 'ready' if data.get('ros_ready') else 'waiting - start/check ROS packages')
        if data.get('ros_error'): print('ROS error:',data['ros_error'])
        break
    except Exception:
        if attempt==14: raise SystemExit('Gateway failed. Inspect: journalctl -u robo-monitor -n 80 --no-pager')
        time.sleep(1)
PY
sudo systemctl is-active --quiet robo-monitor.service
sudo tailscale serve --bg --https=443 http://127.0.0.1:8000
echo 'Vercel must already contain the updated UI. Its Gateway connection must use the HTTPS address above.'
echo 'Logs: journalctl -u robo-monitor -f'
