"""ROS and camera workers. The gateway never publishes driving commands."""
import json
import logging
import math
import os
import threading
import time
import xmlrpc.client

from .encoders import compose_lidar_transform, encode
from .throttle import HzThrottle
from .topics import TOPIC_CATALOG

log = logging.getLogger(__name__)


class MasterTransport(xmlrpc.client.Transport):
    def make_connection(self, host):
        connection = super().make_connection(host)
        connection.timeout = 1.0
        return connection


class RosNode:
    def __init__(self, ws_manager, recorder):
        self.ws, self.recorder = ws_manager, recorder
        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.throttle = HzThrottle()
        self.ready = False
        self.error = None
        self.camera_error = None
        self.recording_error = None
        self.camera_seen = None
        self.lidar_calibration = None
        self.topic_stats = {t: {'type': ty, 'last_seen': None, 'error': None}
                            for t, ty, _, _, _ in TOPIC_CATALOG}
        self.thread = threading.Thread(target=self._run, daemon=True, name='monitor-ros')
        self.camera_thread = threading.Thread(target=self._camera, daemon=True, name='monitor-camera')

    def start(self):
        self.thread.start()
        if os.getenv('CAMERA_SOURCE', 'ipc') != 'off':
            self.camera_thread.start()

    def stop(self):
        self.stop_event.set()
        if hasattr(self, 'rospy'):
            self.rospy.signal_shutdown('gateway stopping')
        self.thread.join(timeout=2)
        if self.camera_thread.is_alive():
            self.camera_thread.join(timeout=2)

    def snapshot(self):
        now = time.monotonic()
        with self.lock:
            topics = {t: {'age_sec': None if s['last_seen'] is None else round(now-s['last_seen'], 2),
                          'error': s['error']} for t, s in self.topic_stats.items()}
        return {'ros_ready': self.ready, 'ros_error': self.error,
                'recording_error': self.recording_error,
                'ros_worker_alive': self.thread.is_alive(), 'topics': topics,
                'camera_age_sec': None if self.camera_seen is None else round(now-self.camera_seen, 2),
                'camera_error': self.camera_error, 'camera_source': os.getenv('CAMERA_SOURCE', 'ipc')}

    def _run(self):
        try:
            import rospy
            import roslib.message
            import tf2_ros
            self.rospy = rospy
            uri = os.getenv('ROS_MASTER_URI', 'http://127.0.0.1:11311')
            master = xmlrpc.client.ServerProxy(uri, transport=MasterTransport())
            # Start before roscore without pretending ROS is ready.
            while not self.stop_event.is_set():
                try:
                    code, _, pid = master.getPid('/robo_monitor_gateway')
                    if code == 1:
                        break
                except (OSError, xmlrpc.client.Error):
                    pass
                self.stop_event.wait(1)
            if self.stop_event.is_set():
                return
            rospy.init_node('robo_monitor_gateway', anonymous=False, disable_signals=True)
            self.tf = tf2_ros.Buffer(cache_time=rospy.Duration(10))
            self.tf_listener = tf2_ros.TransformListener(self.tf)
            subscribers = []
            for topic, type_name, category, hz, ttl in TOPIC_CATALOG:
                cls = roslib.message.get_message_class(type_name)
                if cls is None:
                    raise RuntimeError('Missing ROS message %s; source catkin_ws/devel/setup.bash' % type_name)
                subscribers.append(rospy.Subscriber(topic, cls,
                    self._callback(topic, type_name, category, hz, ttl), queue_size=1))
            self.ready = True
            while not self.stop_event.wait(1) and not rospy.is_shutdown():
                code, _, new_pid = master.getPid('/robo_monitor_gateway')
                if code != 1 or new_pid != pid:
                    raise RuntimeError('ROS master changed; service restart required')
        except Exception as exc:
            self.error = str(exc)
            log.exception('ROS worker stopped')
        finally:
            self.ready = False

    def _callback(self, topic, type_name, category, hz, ttl):
        def callback(msg):
            with self.lock:
                self.topic_stats[topic]['last_seen'] = time.monotonic()
            if not self.throttle.allow(topic, hz):
                return
            try:
                payload = encode(msg, type_name, topic=topic,
                    map_frame=os.getenv('MAP_FRAME', 'map'),
                    lookup=self._lookup)
                # Reject invalid geometry; never replace failed TF with identity/latest TF.
                json.dumps(payload, allow_nan=False)
                header = getattr(msg, 'header', None)
                stamp = header.stamp.to_sec() if header is not None else None
                age = max(0.0, self.rospy.Time.now().to_sec()-stamp) if stamp and ttl else 0.0
                self.ws.broadcast_text_threadsafe({'topic': topic, 'category': category,
                    'stamp': time.time(), 'source_stamp': stamp, 'source_age_sec': age,
                    'ttl': ttl, 'data': payload})
                try:
                    self.recorder.write(topic, type_name, category, msg)
                    self.recording_error = None
                except Exception as exc:
                    self.recording_error = str(exc)[:240]
                    self.rospy.logwarn_throttle(5, 'monitor recorder: %s', exc)
                with self.lock:
                    self.topic_stats[topic]['error'] = None
            except Exception as exc:
                self.ws.invalidate(topic)
                with self.lock:
                    self.topic_stats[topic]['error'] = str(exc)[:240]
                self.rospy.logwarn_throttle(5, 'monitor %s: %s', topic, exc)
        return callback

    def _lookup(self, target, source, stamp):
        mode = os.getenv('LIDAR_TRANSFORM_SOURCE', 'planner_params')
        if mode not in ('planner_params', 'tf'):
            raise ValueError('LIDAR_TRANSFORM_SOURCE must be planner_params or tf')
        if source == os.getenv('LIDAR_FRAME', 'velodyne') and mode == 'planner_params':
            if self.lidar_calibration is None:
                prefix = os.getenv('LIDAR_PARAM_PREFIX', '/modular_lattice_planner_v1/perception')
                values = [float(self.rospy.get_param(prefix+'/'+key)) for key in
                          ('lidar_to_base_x', 'lidar_to_base_y', 'lidar_to_base_yaw_deg')]
                if not all(math.isfinite(v) for v in values):
                    raise ValueError('invalid planner LiDAR calibration')
                self.lidar_calibration = values
            parent = self.tf.lookup_transform(target, 'base_link', stamp, self.rospy.Duration(0.03)).transform
            x, y, degrees = self.lidar_calibration
            return compose_lidar_transform(parent, x, y, math.radians(degrees))
        return self.tf.lookup_transform(target, source, stamp, self.rospy.Duration(0.03)).transform

    def _camera(self):
        try:
            import cv2
            import numpy as np
            import zmq
            cv2.setNumThreads(1)
            source = os.getenv('CAMERA_SOURCE', 'ipc')
            if source != 'ipc':
                raise ValueError('CAMERA_SOURCE must be ipc or off')
            topic = os.getenv('CAMERA_TOPIC', 'camera/top')
            socket = zmq.Context.instance().socket(zmq.SUB)
            socket.setsockopt(zmq.RCVHWM, 2)
            socket.setsockopt(zmq.LINGER, 0)
            socket.setsockopt_string(zmq.SUBSCRIBE, topic)
            socket.connect(os.getenv('CAMERA_ENDPOINT', 'ipc:///tmp/morai_udp_bridge.ipc'))
            last_stamp = None
            try:
                while not self.stop_event.wait(0.2):
                    parts = None
                    # Bounded drain even if a publisher is faster than the consumer.
                    for _ in range(16):
                        if not socket.poll(0):
                            break
                        parts = socket.recv_multipart()
                    if parts is None:
                        continue
                    self.camera_seen = time.monotonic()
                    if not self.ws.has_camera_clients():
                        continue
                    try:
                        name, metadata, jpeg = parts
                        header = json.loads(metadata)
                        if name.decode() != topic or header['kind'] != 'camera':
                            continue
                        stamp = header['timestamp_ns']
                        if stamp == last_stamp:
                            continue
                        last_stamp = stamp
                        image = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
                        if image is None:
                            raise ValueError('invalid camera JPEG')
                        h, w = image.shape[:2]
                        if max(w, h) > 640:
                            scale = 640 / max(w, h)
                            image = cv2.resize(image, (round(w*scale), round(h*scale)), interpolation=cv2.INTER_AREA)
                        ok, buf = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 60])
                        if ok:
                            self.ws.broadcast_binary_threadsafe(buf.tobytes())
                            self.camera_error = None
                    except Exception as exc:
                        self.camera_error = str(exc)[:240]
            finally:
                socket.close()
        except Exception as exc:
            self.camera_error = str(exc)[:240]
            log.exception('Camera unavailable; telemetry continues')
