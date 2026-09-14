import asyncio
import json
import math
import tempfile
import unittest
from types import SimpleNamespace as NS

from gateway.encoders import compose_lidar_transform, encode, transform_point
from gateway.recorder import Recorder
from gateway.ws_manager import WSManager


def header(frame='base_link', stamp=10):
    return NS(frame_id=frame, stamp=NS(to_sec=lambda: stamp))


def path(count, z=0):
    return NS(header=header(), poses=[NS(pose=NS(position=NS(x=i,y=0,z=z))) for i in range(count)])


class EncodingTests(unittest.TestCase):
    def test_planner_lidar_extrinsic_composition(self):
        parent=NS(translation=NS(x=1000,y=2000,z=0),rotation=NS(x=0,y=0,z=math.sin(math.pi/4),w=math.cos(math.pi/4)))
        combined=compose_lidar_transform(parent,1.144,0,math.pi/2)
        self.assertEqual(transform_point(NS(x=10,y=0,z=0),combined),{'x':990,'y':2001.144})

    def test_missing_planner_extrinsic_is_error(self):
        from gateway.ros_node import RosNode
        node=RosNode(WSManager(),None)
        def missing(name): raise KeyError(name)
        node.rospy=NS(get_param=missing)
        with self.assertRaises(KeyError): node._lookup('map','velodyne',header().stamp)
        self.assertIsNone(node.lidar_calibration)

    def test_inf_nan(self):
        for value, label in [(math.inf,'inf'), (-math.inf,'-inf'), (math.nan,'nan')]:
            encoded=encode(NS(data=value),'std_msgs/Float64')
            self.assertEqual(encoded, {'data':None,'nonfinite':label})
            json.dumps(encoded, allow_nan=False)

    def test_transform_at_stamp_and_decimation(self):
        called=[]
        def lookup(target,source,stamp):
            called.append((target,source,stamp.to_sec()))
            return NS(translation=NS(x=302000,y=4124000,z=0),
                      rotation=NS(x=0,y=0,z=math.sin(math.pi/4),w=math.cos(math.pi/4)))
        result=encode(path(1001),'nav_msgs/Path',lookup=lookup,max_points=100)
        self.assertEqual(called,[('map','base_link',10)])
        self.assertEqual(result['frame_id'],'map')
        self.assertEqual(len(result['poses']),100)
        self.assertEqual(result['poses'][0],{'x':302000,'y':4124000})
        self.assertEqual(result['poses'][-1],{'x':302000,'y':4125000})
        self.assertEqual(result['n'],1001)

    def test_no_tf_fallback(self):
        with self.assertRaises(ValueError): encode(path(2),'nav_msgs/Path')
        def missing(*args): raise RuntimeError('TF not available')
        with self.assertRaises(RuntimeError): encode(path(2),'nav_msgs/Path',lookup=missing)

    def test_speed_is_not_altitude(self):
        transform=NS(translation=NS(x=0,y=0,z=0),rotation=NS(x=0,y=math.sin(0.1),z=0,w=math.cos(0.1)))
        result=encode(path(2,90),'nav_msgs/Path',lookup=lambda *a:transform,topic='/highway/selected_path_with_speed')
        self.assertEqual(result['poses'][0],{'x':0,'y':0,'speed_kph':90})

    def test_control_type1_unused_speed(self):
        msg=NS(longlCmdType=1,accel=0.2,brake=0,steering=0.1,velocity=0)
        self.assertIsNone(encode(msg,'morai_msgs/CtrlCmd')['velocity_kph'])

    def test_latched_map_path(self):
        msg=path(3);msg.header=header('map',0)
        self.assertEqual(encode(msg,'nav_msgs/Path')['n'],3)

    def test_recorder_heterogeneous_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            r=Recorder(directory);r.start()
            r.write('/number','std_msgs/Float64','control',NS(data=1.5))
            r.write('/ctrl','morai_msgs/CtrlCmd','control',NS(longlCmdType=1,accel=0.2,brake=0.5,steering=0,velocity=0))
            target=r.session_dir/'control.csv';r.stop()
            import csv
            with target.open() as f: rows=list(csv.DictReader(f))
            self.assertEqual(json.loads(rows[1]['data_json'])['brake'],0.5)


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
