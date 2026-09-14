"""One latest value per topic and one sender per client, without send queues."""
import asyncio
import json
import threading
import time


class WSManager:
    def __init__(self, hz=5.0, send_timeout=2.0, max_clients=8):
        self.period = 1.0 / hz
        self.send_timeout = send_timeout
        self.max_clients = max_clients
        self.lock = threading.Lock()
        self.latest = {}
        self.revision = 0
        self.camera = None
        self.camera_clients = 0
        self.text_clients = 0
        self.slow_disconnects = 0
        self.health = lambda: {}

    def broadcast_text_threadsafe(self, payload):
        # ROS callbacks overwrite a topic slot; they never schedule coroutines.
        with self.lock:
            previous = self.latest.get(payload['topic'])
            if payload.get('ttl', 1) is None and previous and previous[1]['data'] == payload['data']:
                self.latest[payload['topic']] = (previous[0], payload, time.monotonic())
                return
            self.revision += 1
            self.latest[payload['topic']] = (self.revision, payload, time.monotonic())

    def invalidate(self, topic):
        with self.lock:
            self.latest.pop(topic, None)

    def broadcast_binary_threadsafe(self, data):
        with self.lock:
            self.revision += 1
            self.camera = (self.revision, data, time.monotonic())

    def has_camera_clients(self):
        with self.lock:
            return self.camera_clients > 0

    def batch(self, versions):
        now = time.monotonic()
        with self.lock:
            items = list(self.latest.items())
        topics, freshness, current = [], {}, {}
        for topic, (revision, payload, received) in items:
            current[topic] = revision
            freshness[topic] = round(now - received + payload.get('source_age_sec', 0.0), 3)
            if versions.get(topic) != revision:
                topics.append(payload)
        return {'type': 'batch', 'topics': topics, 'ages': freshness,
                'health': self.health()}, current

    async def serve(self, ws, camera=False):
        counter = 'camera_clients' if camera else 'text_clients'
        with self.lock:
            full = getattr(self, counter) >= self.max_clients
            if not full:
                setattr(self, counter, getattr(self, counter) + 1)
        if full:
            await ws.close(code=1013)
            return
        versions, camera_revision = {}, -1
        client_sent_ms = None

        async def receive():
            nonlocal client_sent_ms
            while True:
                event = await ws.receive()
                if event['type'] == 'websocket.disconnect':
                    return
                if event.get('text'):
                    try:
                        ping = json.loads(event['text'])
                        if ping.get('type') == 'ping' and isinstance(ping.get('sent_ms'), int):
                            client_sent_ms = ping['sent_ms']
                    except (ValueError, AttributeError):
                        pass

        async def send():
            nonlocal versions, camera_revision
            while True:
                if camera:
                    with self.lock:
                        frame = self.camera
                    if frame and frame[0] != camera_revision and time.monotonic()-frame[2] < 1.0:
                        await asyncio.wait_for(ws.send_bytes(frame[1]), self.send_timeout)
                        camera_revision = frame[0]
                else:
                    if client_sent_ms is None:
                        await asyncio.sleep(self.period)
                        continue
                    payload, current = self.batch(versions)
                    payload['echo_ms'] = client_sent_ms
                    message = json.dumps(payload, allow_nan=False, separators=(',', ':'))
                    await asyncio.wait_for(ws.send_text(message), self.send_timeout)
                    # Ack only successful sends so slow clients cannot miss latched topics.
                    versions = current
                await asyncio.sleep(self.period)

        tasks = []
        try:
            await ws.accept()
            tasks = [asyncio.create_task(receive()), asyncio.create_task(send())]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except asyncio.TimeoutError:
            self.slow_disconnects += 1
        except (RuntimeError, OSError):
            pass
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            with self.lock:
                setattr(self, counter, getattr(self, counter)-1)
            try:
                await asyncio.wait_for(ws.close(), 0.5)
            except Exception:
                pass
