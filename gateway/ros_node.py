"""Reliable subscribers for the monitor's original ROS topic contract."""
import json
import logging
import os
import threading
import time
import xmlrpc.client

from .encoders import encode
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
        self.topic_stats = {t: {'type': ty, 'last_seen': None, 'error': None}
                            for t, ty, _, _, _ in TOPIC_CATALOG}
        self.thread = threading.Thread(target=self._run, daemon=True, name='monitor-ros')

    def start(self):
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        if hasattr(self, 'rospy'):
            self.rospy.signal_shutdown('gateway stopping')
        self.thread.join(timeout=2)

    def snapshot(self):
        now = time.monotonic()
        with self.lock:
            topics = {t: {'age_sec': None if s['last_seen'] is None else round(now-s['last_seen'], 2),
                          'error': s['error']} for t, s in self.topic_stats.items()}
        return {'ros_ready': self.ready, 'ros_error': self.error,
                'recording_error': self.recording_error,
                'ros_worker_alive': self.thread.is_alive(), 'topics': topics,
                'camera_age_sec': None if self.camera_seen is None else round(now-self.camera_seen, 2),
                'camera_error': self.camera_error, 'camera_source': 'ros:/traffic_cam/image_raw'}

    def _run(self):
        try:
            import rospy
            import roslib.message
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
                if category == 'camera':
                    self._publish_ros_camera(msg)
                    return
                payload = encode(msg, type_name)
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
                if category == 'camera':
                    self.camera_error = str(exc)[:240]
                with self.lock:
                    self.topic_stats[topic]['error'] = str(exc)[:240]
                self.rospy.logwarn_throttle(5, 'monitor %s: %s', topic, exc)
        return callback

    def _publish_ros_camera(self, msg):
        self.camera_seen = time.monotonic()
        if not self.ws.has_camera_clients():
            return
        import cv2
        image = image_msg_to_bgr(msg)
        height, width = image.shape[:2]
        if max(width, height) > 640:
            scale = 640.0 / max(width, height)
            image = cv2.resize(
                image,
                (round(width * scale), round(height * scale)),
                interpolation=cv2.INTER_AREA,
            )
        ok, buffer = cv2.imencode('.jpg', image, [cv2.IMWRITE_JPEG_QUALITY, 60])
        if not ok:
            raise ValueError('camera JPEG encoding failed')
        self.ws.broadcast_binary_threadsafe(buffer.tobytes())
        self.camera_error = None

def image_msg_to_bgr(msg):
    """Convert common sensor_msgs/Image encodings to an OpenCV BGR image."""
    import cv2
    import numpy as np

    encoding = msg.encoding.lower()
    height = int(msg.height)
    width = int(msg.width)
    step = int(msg.step)
    raw = np.frombuffer(msg.data, dtype=np.uint8)

    if encoding in ('bgr8', 'rgb8'):
        image = raw.reshape((height, step // 3, 3))[:, :width, :]
        return cv2.cvtColor(image, cv2.COLOR_RGB2BGR) if encoding == 'rgb8' else image
    if encoding in ('bgra8', 'rgba8'):
        image = raw.reshape((height, step // 4, 4))[:, :width, :]
        code = cv2.COLOR_RGBA2BGR if encoding == 'rgba8' else cv2.COLOR_BGRA2BGR
        return cv2.cvtColor(image, code)
    if encoding in ('mono8', '8uc1'):
        image = raw.reshape((height, step))[:, :width]
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if encoding == '8uc3':
        return raw.reshape((height, step // 3, 3))[:, :width, :]
    raise ValueError('unsupported camera encoding: %s' % msg.encoding)
