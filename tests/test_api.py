import importlib
import importlib.util
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch


class FakeRos:
    def __init__(self, ws, recorder):
        self.thread=SimpleNamespace(is_alive=lambda:True)
    def start(self): pass
    def stop(self): pass
    def snapshot(self): return {'ros_ready':False,'ros_error':None,'topics':{}}


@unittest.skipUnless(importlib.util.find_spec('fastapi') and importlib.util.find_spec('httpx'),
                     'Install requirements.txt and httpx==0.27.2 for API tests')
class ApiTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ, {'GATEWAY_TOKEN':'test-'+'a'*32,
            'ALLOWED_ORIGINS':'http://localhost:3000','RECORDINGS_DIR':self.temp.name})
        self.env.start()
        import gateway.main
        self.main=importlib.reload(gateway.main)
        self.ros=patch.object(self.main,'RosNode',FakeRos)
        self.ros.start()
        from fastapi.testclient import TestClient
        self.client=TestClient(self.main.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        self.ros.stop();self.env.stop();self.temp.cleanup()

    def test_http_auth_and_readiness(self):
        self.assertEqual(self.client.get('/api/health').status_code,401)
        result=self.client.get('/api/health',headers={'X-Gateway-Token':'test-'+'a'*32})
        self.assertEqual(result.status_code,200)
        self.assertFalse(result.json()['ros_ready'])

    def test_websocket_batch_and_origin(self):
        from starlette.websockets import WebSocketDisconnect
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect('/ws',headers={'origin':'http://evil.test'},
                    subprotocols=['auth.test-'+'a'*32]): pass
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect('/ws',headers={'origin':'http://localhost:3000'},
                    subprotocols=['auth.wrong']): pass
        with self.client.websocket_connect('/ws',headers={'origin':'http://localhost:3000'},
                subprotocols=['auth.test-'+'a'*32]) as ws:
            ws.send_json({'type':'ping','sent_ms':12345})
            batch=ws.receive_json()
            self.assertEqual(batch['type'],'batch')
            self.assertEqual(batch['echo_ms'],12345)

    def test_cors_and_recording(self):
        response=self.client.options('/api/session/start',headers={'origin':'http://localhost:3000',
            'access-control-request-method':'POST','access-control-request-headers':'X-Gateway-Token,Content-Type'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.headers['access-control-allow-origin'],'http://localhost:3000')
        headers={'X-Gateway-Token':'test-'+'a'*32}
        self.assertTrue(self.client.post('/api/session/start',json={'label':'test'},headers=headers).json()['recording'])
        self.assertFalse(self.client.post('/api/session/stop',headers=headers).json()['recording'])
