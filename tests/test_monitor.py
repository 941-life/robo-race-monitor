import asyncio
import json
import math
import tempfile
import unittest
from types import SimpleNamespace as NS

from gateway.encoders import encode
from gateway.recorder import Recorder
from gateway.topics import TOPIC_CATALOG
from gateway.ws_manager import WSManager


def header(frame='base_link', stamp=10):
    return NS(frame_id=frame, stamp=NS(to_sec=lambda: stamp))


def path(count):
    return NS(header=header('utm'), poses=[NS(pose=NS(position=NS(x=i,y=i+1,z=0))) for i in range(count)])


class EncodingTests(unittest.TestCase):
    def test_original_topic_contract(self):
        topics = {entry[0] for entry in TOPIC_CATALOG}
        self.assertIn('/monitoring/gpp/current_path', topics)
        self.assertIn('/gps_utm_odom', topics)
        self.assertIn('/traffic_cam/image_raw', topics)
        self.assertNotIn('/highway/region', topics)
        self.assertNotIn('/objects', topics)
        self.assertNotIn('/ctrl_cmd', topics)

    def test_inf_nan(self):
        for value, label in [(math.inf,'inf'), (-math.inf,'-inf'), (math.nan,'nan')]:
            encoded=encode(NS(data=value),'std_msgs/Float64')
            self.assertEqual(encoded, {'data':None,'nonfinite':label})
            json.dumps(encoded, allow_nan=False)

    def test_path_coordinates_are_unchanged_and_decimated(self):
        result=encode(path(1001),'nav_msgs/Path',max_points=100)
        self.assertEqual(result['frame_id'],'utm')
        self.assertEqual(len(result['poses']),100)
        self.assertEqual(result['poses'][0],{'x':0.0,'y':1.0})
        self.assertEqual(result['poses'][-1],{'x':1000.0,'y':1001.0})
        self.assertEqual(result['n'],1001)

    def test_original_point_payload(self):
        self.assertEqual(
            encode(NS(x=1.5, y=-2.0, z=0.25), 'geometry_msgs/Point'),
            {'x': 1.5, 'y': -2.0, 'z': 0.25},
        )

    def test_odometry_keeps_published_frame(self):
        msg = NS(
            header=header('utm'),
            pose=NS(pose=NS(
                position=NS(x=302000.0, y=4124000.0),
                orientation=NS(x=0.0, y=0.0, z=0.0, w=1.0),
            )),
        )
        self.assertEqual(encode(msg, 'nav_msgs/Odometry'), {
            'x': 302000.0, 'y': 4124000.0, 'yaw': 0.0, 'frame_id': 'utm',
        })

    def test_recorder_heterogeneous_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            r=Recorder(directory);r.start()
            r.write('/number','std_msgs/Float64','control',NS(data=1.5))
            r.write('/point','geometry_msgs/Point','control',NS(x=1.0,y=2.0,z=3.0))
            target=r.session_dir/'control.csv';r.stop()
            import csv
            with target.open() as f: rows=list(csv.DictReader(f))
            self.assertEqual(json.loads(rows[1]['data_json'])['z'],3.0)


class Socket:
    def __init__(self, slow=False):
        self.slow=slow;self.messages=[];self.disconnected=asyncio.Event();self.closed=False;self.ping_sent=False
    async def accept(self): pass
    async def close(self,code=1000): self.closed=True;self.disconnected.set()
    async def receive(self):
        if not self.ping_sent:
            self.ping_sent=True
            return {'type':'websocket.receive','text':json.dumps({'type':'ping','sent_ms':12345})}
        await self.disconnected.wait()
        return {'type':'websocket.disconnect'}
    async def send_text(self,message):
        if self.slow: await asyncio.Event().wait()
        self.messages.append(json.loads(message))
    async def send_bytes(self,data):
        if self.slow: await asyncio.Event().wait()
        self.messages.append(data)


class TransmissionTests(unittest.IsolatedAsyncioTestCase):
    def payload(self, topic, data):
        return {'topic':topic,'data':data,'ttl':1,'stamp':0}

    async def test_bounded_latest_and_snapshot(self):
        m=WSManager()
        for i in range(10000): m.broadcast_text_threadsafe(self.payload('/value',i))
        m.broadcast_text_threadsafe(self.payload('/latched','map'))
        self.assertEqual(len(m.latest),2)
        batch,versions=m.batch({})
        self.assertEqual(batch['topics'][0]['data'],9999)
        self.assertEqual(m.batch(versions)[0]['topics'],[])
        self.assertEqual(len(m.batch({})[0]['topics']),2)
        m.invalidate('/value')
        self.assertNotIn('/value',m.batch(versions)[0]['ages'])

    async def test_slow_client_does_not_block_other_client(self):
        m=WSManager(hz=50,send_timeout=0.05)
        slow,fast=Socket(True),Socket()
        jobs=[asyncio.create_task(m.serve(slow)),asyncio.create_task(m.serve(fast))]
        async def latest_delivered():
            while not any(topic['data']==9 for batch in fast.messages for topic in batch['topics']):
                await asyncio.sleep(0.01)
        try:
            for i in range(10):
                m.broadcast_text_threadsafe(self.payload('/value',i))
                await asyncio.sleep(0.01)
            await asyncio.wait_for(latest_delivered(), timeout=2)
            await asyncio.wait_for(jobs[0], timeout=1)
            self.assertTrue(slow.closed)
            self.assertFalse(fast.closed)
            self.assertEqual(m.slow_disconnects,1)
        finally:
            for socket in (slow,fast): socket.disconnected.set()
            await asyncio.gather(*jobs)
        self.assertEqual(m.text_clients,0)

    async def test_latest_camera_frame_only(self):
        m=WSManager()
        for i in range(1000):m.broadcast_binary_threadsafe(str(i).encode())
        self.assertEqual(m.camera[1],b'999')

    async def test_unchanged_static_path_not_resent(self):
        m=WSManager()
        p={'topic':'/map','data':{'poses':[1,2]},'ttl':None}
        m.broadcast_text_threadsafe(p)
        _,versions=m.batch({})
        m.broadcast_text_threadsafe(p)
        self.assertEqual(m.batch(versions)[0]['topics'],[])
        self.assertEqual(len(m.batch({})[0]['topics']),1)

    async def test_client_limit(self):
        m=WSManager(max_clients=0)
        socket=Socket();await m.serve(socket)
        self.assertTrue(socket.closed)
        self.assertEqual(m.text_clients,0)


if __name__=='__main__': unittest.main()
