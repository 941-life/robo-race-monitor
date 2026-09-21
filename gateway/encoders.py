"""Encode the original monitor messages without changing their coordinates."""
import math


def finite(value):
    value = float(value)
    return value if math.isfinite(value) else None


def quaternion_yaw(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y), 1-2*(q.y*q.y+q.z*q.z))


def encode(msg, type_name, *, max_points=300):
    if type_name in ('std_msgs/Float64', 'std_msgs/Float32'):
        value = float(msg.data)
        return {'data': finite(value), 'nonfinite':
                ('inf' if value > 0 else '-inf') if math.isinf(value) else
                'nan' if math.isnan(value) else None}
    if type_name in ('std_msgs/String', 'std_msgs/Int32', 'std_msgs/Bool'):
        return {'data': msg.data[:4096] if isinstance(msg.data, str) else msg.data}
    if type_name == 'geometry_msgs/Point':
        return {'x': finite(msg.x), 'y': finite(msg.y), 'z': finite(msg.z)}
    if type_name == 'nav_msgs/Path':
        count = len(msg.poses)
        ids = range(count) if count <= max_points else [
            round(i*(count-1)/(max_points-1)) for i in range(max_points)]
        return {
            'frame_id': msg.header.frame_id,
            'n': count,
            'poses': [
                {
                    'x': finite(msg.poses[i].pose.position.x),
                    'y': finite(msg.poses[i].pose.position.y),
                }
                for i in ids
            ],
        }
    if type_name == 'nav_msgs/Odometry':
        position = msg.pose.pose.position
        return {
            'x': finite(position.x),
            'y': finite(position.y),
            'yaw': finite(quaternion_yaw(msg.pose.pose.orientation)),
            'frame_id': msg.header.frame_id,
        }
    raise ValueError('unsupported type: '+type_name)


def encode_csv_row(msg, type_name):
    if type_name.startswith('std_msgs/') or type_name == 'geometry_msgs/Point':
        return encode(msg, type_name)
    if type_name == 'nav_msgs/Odometry':
        p = msg.pose.pose.position
        return {'frame_id': msg.header.frame_id, 'x': p.x, 'y': p.y,
                'yaw': quaternion_yaw(msg.pose.pose.orientation)}
    if type_name == 'nav_msgs/Path':
        return {'n_poses': len(msg.poses), 'frame_id': msg.header.frame_id}
    return {}
