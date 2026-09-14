"""Compact display messages. Geometry uses TF at the measurement stamp."""
import math
from types import SimpleNamespace


def compose_lidar_transform(parent, x, y, yaw):
    """map<-base TF composed with the planner's explicit base<-LiDAR extrinsic."""
    p, t = parent.rotation, parent.translation
    c, s = math.cos(yaw/2), math.sin(yaw/2)
    q = SimpleNamespace(x=p.x*c+p.y*s, y=p.y*c-p.x*s,
                        z=p.z*c+p.w*s, w=p.w*c-p.z*s)
    ux, uy, uz = -2*p.z*y, 2*p.z*x, 2*(p.x*y-p.y*x)
    translation = SimpleNamespace(x=t.x+x+p.w*ux+p.y*uz-p.z*uy,
                                  y=t.y+y+p.w*uy+p.z*ux-p.x*uz,
                                  z=t.z+p.w*uz+p.x*uy-p.y*ux)
    return SimpleNamespace(rotation=q, translation=translation)


def finite(value):
    value = float(value)
    return value if math.isfinite(value) else None


def quaternion_yaw(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))


def transform_point(point, transform):
    if transform is None:
        return {'x': round(point.x, 3), 'y': round(point.y, 3)}
    q, t = transform.rotation, transform.translation
    px, py, pz = point.x, point.y, point.z
    ux, uy, uz = 2*(q.y*pz-q.z*py), 2*(q.z*px-q.x*pz), 2*(q.x*py-q.y*px)
    return {'x': round(px+q.w*ux+q.y*uz-q.z*uy+t.x, 3),
            'y': round(py+q.w*uy+q.z*ux-q.x*uz+t.y, 3)}


def encode(msg, type_name, *, lookup=None, map_frame='map', max_points=300, topic=''):
    if type_name in ('std_msgs/Float64', 'std_msgs/Float32'):
        value = float(msg.data)
        return {'data': finite(value), 'nonfinite':
                ('inf' if value > 0 else '-inf') if math.isinf(value) else
                'nan' if math.isnan(value) else None}
    if type_name in ('std_msgs/String', 'std_msgs/Int32', 'std_msgs/Bool'):
        return {'data': msg.data[:4096] if isinstance(msg.data, str) else msg.data}
    if type_name == 'morai_msgs/CtrlCmd':
        return {'mode': msg.longlCmdType, 'accel': finite(msg.accel),
                'brake': finite(msg.brake), 'steering_rad': finite(msg.steering),
                'velocity_kph': finite(msg.velocity) if msg.longlCmdType == 2 else None}
    source = msg.header.frame_id.lstrip('/')
    if not source:
        raise ValueError('missing frame_id')
    transform = None
    if source != map_frame:
        if lookup is None or msg.header.stamp.to_sec() <= 0:
            raise ValueError('stamped TF required: %s -> %s' % (source, map_frame))
        transform = lookup(map_frame, source, msg.header.stamp)
    base = {'frame_id': map_frame, 'source_frame': source}
    if type_name == 'nav_msgs/Path':
        count = len(msg.poses)
        ids = range(count) if count <= max_points else [
            round(i*(count-1)/(max_points-1)) for i in range(max_points)]
        points = []
        for i in ids:
            p = msg.poses[i].pose.position
            # This one contract stores speed in z, not altitude.
            if topic == '/highway/selected_path_with_speed':
                point = transform_point(SimpleNamespace(x=p.x, y=p.y, z=0.0), transform)
                point['speed_kph'] = finite(p.z)
            else:
                point = transform_point(p, transform)
            points.append(point)
        return {**base, 'n': count, 'poses': points}
    if type_name == 'nav_msgs/Odometry':
        yaw = quaternion_yaw(msg.pose.pose.orientation)
        if transform is not None:
            yaw += quaternion_yaw(transform.rotation)
        return {**base, **transform_point(msg.pose.pose.position, transform), 'yaw': yaw}
    if type_name == 'gadis_perception_msgs/ObjectArray':
        objects = []
        for obj in msg.objects[:64]:
            points = [transform_point(p, transform) for p in obj.bbox3d_points]
            objects.append({'id': obj.id, 'class_name': obj.class_name,
                            'predicted': obj.is_predicted, 'lidar_only': obj.is_lidar_only,
                            'measurement_time': obj.measurement_time.to_sec(),
                            'x': sum(p['x'] for p in points)/len(points),
                            'y': sum(p['y'] for p in points)/len(points)})
        return {**base, 'objects': objects, 'total': len(msg.objects),
                'sensor_healthy': msg.sensor_healthy, 'sensor_stale_s': finite(msg.sensor_stale_s)}
    raise ValueError('unsupported type: '+type_name)


def encode_csv_row(msg, type_name):
    if type_name.startswith('std_msgs/') or type_name == 'morai_msgs/CtrlCmd':
        return encode(msg, type_name)
    if type_name == 'nav_msgs/Odometry':
        p = msg.pose.pose.position
        return {'frame_id': msg.header.frame_id, 'x': p.x, 'y': p.y,
                'yaw': quaternion_yaw(msg.pose.pose.orientation)}
    if type_name == 'gadis_perception_msgs/ObjectArray':
        return {'count': len(msg.objects), 'sensor_healthy': msg.sensor_healthy,
                'sensor_stale_s': finite(msg.sensor_stale_s)}
    return {}
