"""Authenticated read-only telemetry and local recording API."""
import asyncio
import os
import secrets
import socket
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .recorder import Recorder
from .ros_node import RosNode
from .ws_manager import WSManager

ws_manager = WSManager()
recorder = Recorder(base_dir=os.getenv('RECORDINGS_DIR', './recordings'))
ros_node = None
gateway_token = os.getenv('GATEWAY_TOKEN', '').strip()
allowed_origins = [x.strip().rstrip('/') for x in os.getenv('ALLOWED_ORIGINS', '').split(',') if x.strip()]


def require_gateway_token(x_gateway_token: Optional[str] = Header(default=None)):
    if not x_gateway_token or not secrets.compare_digest(x_gateway_token, gateway_token):
        raise HTTPException(status_code=401, detail='Unauthorized')


def notify_systemd(message):
    address = os.getenv('NOTIFY_SOCKET')
    if address:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.connect('\0'+address[1:] if address.startswith('@') else address)
            sock.sendall(message.encode())


async def watchdog():
    while True:
        # HTTP alive but ROS worker dead must also trigger systemd recovery.
        if ros_node.thread.is_alive():
            notify_systemd('WATCHDOG=1')
        await asyncio.sleep(2)


@asynccontextmanager
async def lifespan(app):
    global ros_node
    if len(gateway_token) < 24:
        raise RuntimeError('Set GATEWAY_TOKEN to a random value of at least 24 characters')
    if not allowed_origins or '*' in allowed_origins:
        raise RuntimeError('ALLOWED_ORIGINS must list exact frontend HTTPS origins')
    ros_node = RosNode(ws_manager, recorder)
    ws_manager.health = lambda: {**ros_node.snapshot(), 'slow_disconnects': ws_manager.slow_disconnects}
    ros_node.start()
    notify_systemd('READY=1')
    task = asyncio.create_task(watchdog())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await asyncio.get_running_loop().run_in_executor(None, ros_node.stop)
        recorder.stop()


app = FastAPI(lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=allowed_origins,
                   allow_methods=['GET', 'POST'], allow_headers=['Content-Type', 'X-Gateway-Token'])


class StartReq(BaseModel):
    label: Optional[str] = None


@app.get('/api/health', dependencies=[Depends(require_gateway_token)])
def health():
    return {'gateway': 'running', 'protocol_version': 2, **ws_manager.health()}


@app.get('/api/session/status', dependencies=[Depends(require_gateway_token)])
def session_status():
    return recorder.status()


@app.post('/api/session/start', dependencies=[Depends(require_gateway_token)])
def session_start(req: StartReq):
    return recorder.start(label=req.label)


@app.post('/api/session/stop', dependencies=[Depends(require_gateway_token)])
def session_stop():
    return recorder.stop()


async def stream(ws, camera=False):
    # Token travels in a subprotocol, not a URL or the public Vercel JS bundle.
    supplied = ws.headers.get('sec-websocket-protocol', '').split(',')
    supplied = next((s.strip()[5:] for s in supplied if s.strip().startswith('auth.')), '')
    if ws.headers.get('origin', '').rstrip('/') not in allowed_origins or not secrets.compare_digest(supplied, gateway_token):
        await ws.close(code=1008)
        return
    await ws_manager.serve(ws, camera=camera)


@app.websocket('/ws')
async def ws_text(ws: WebSocket):
    await stream(ws)


@app.websocket('/ws/camera')
async def ws_camera(ws: WebSocket):
    await stream(ws, camera=True)
