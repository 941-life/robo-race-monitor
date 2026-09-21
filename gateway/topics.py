"""Original race-monitor ROS topic contract.

Each entry is: topic, ROS type, category, UI publish rate, stale timeout.
Static metadata and global paths intentionally have no stale timeout.
"""

TOPIC_CATALOG = [
    # Control
    ("/cross_track_error", "std_msgs/Float64", "control", 10, 1.0),
    ("/steer_deg", "std_msgs/Float64", "control", 10, 1.0),
    ("/target_vel", "std_msgs/Float64", "control", 10, 1.0),
    ("/current_vel_print", "std_msgs/Float64", "control", 10, 1.0),
    ("/curvature", "std_msgs/Float64", "control", 10, 1.0),
    ("/heading_error", "std_msgs/Float64", "control", 10, 1.0),
    ("/rmse", "std_msgs/Float64", "control", 5, 2.0),
    ("/penalty", "std_msgs/Float64", "control", 5, 2.0),
    # Decision
    ("/region", "std_msgs/String", "decision", 5, 2.0),
    ("/decision", "std_msgs/String", "decision", 5, 2.0),
    ("/monitoring/gpp/region", "std_msgs/String", "decision", 5, 2.0),
    ("/monitoring/gpp/decision", "std_msgs/String", "decision", 5, 2.0),
    ("/monitoring/gpp/estop_decision", "std_msgs/String", "decision", 5, 2.0),
    ("/monitoring/gpp/current_path", "std_msgs/Int32", "decision", 5, 2.0),
    ("/monitoring/gpp/selected_path", "std_msgs/Int32", "decision", 5, 2.0),
    # Config metadata
    ("/monitoring/gpp/path1_file", "std_msgs/String", "config", 1, None),
    ("/monitoring/gpp/path2_file", "std_msgs/String", "config", 1, None),
    ("/monitoring/gpp/region_id", "std_msgs/String", "config", 1, None),
    ("/monitoring/gpp/frame_id", "std_msgs/String", "config", 1, None),
    # Flags
    ("/monitoring/gpp/front_obstacle", "std_msgs/Bool", "flags", 5, 2.0),
    ("/monitoring/gpp/side_obstacle", "std_msgs/Bool", "flags", 5, 2.0),
    ("/monitoring/gpp/camera_stop_active", "std_msgs/Bool", "flags", 5, 2.0),
    ("/monitoring/gpp/lane_change_active", "std_msgs/Bool", "flags", 5, 2.0),
    ("/monitoring/gpp/curve_transition_active", "std_msgs/Bool", "flags", 5, 2.0),
    ("/monitoring/gpp/warning_hold_active", "std_msgs/Bool", "flags", 5, 2.0),
    # Obstacles
    ("/monitoring/gpp/obstacle_one_role", "std_msgs/String", "obstacles", 5, 2.0),
    ("/monitoring/gpp/obstacle_two_role", "std_msgs/String", "obstacles", 5, 2.0),
    ("/monitoring/gpp/obstacle_one_position", "geometry_msgs/Point", "obstacles", 5, 2.0),
    ("/monitoring/gpp/obstacle_two_position", "geometry_msgs/Point", "obstacles", 5, 2.0),
    ("/monitoring/gpp/representative_obstacle_position", "geometry_msgs/Point", "obstacles", 5, 2.0),
    # Path status
    ("/monitoring/gpp/path1_valid", "std_msgs/Bool", "path_status", 5, 2.0),
    ("/monitoring/gpp/path2_valid", "std_msgs/Bool", "path_status", 5, 2.0),
    ("/monitoring/gpp/local_path1_points", "std_msgs/Int32", "path_status", 5, 2.0),
    ("/monitoring/gpp/local_path2_points", "std_msgs/Int32", "path_status", 5, 2.0),
    ("/monitoring/gpp/global_path1_points", "std_msgs/Int32", "path_status", 5, 2.0),
    ("/monitoring/gpp/global_path2_points", "std_msgs/Int32", "path_status", 5, 2.0),
    ("/monitoring/gpp/path1_nearest_distance", "std_msgs/Float32", "path_status", 5, 2.0),
    ("/monitoring/gpp/path2_nearest_distance", "std_msgs/Float32", "path_status", 5, 2.0),
    ("/monitoring/gpp/overlap_lock", "std_msgs/Bool", "path_status", 5, 2.0),
    ("/monitoring/gpp/overlap_separation", "std_msgs/Float32", "path_status", 5, 2.0),
    # Pose and paths
    ("/gps_utm_odom", "nav_msgs/Odometry", "pose", 10, 1.0),
    ("/global_path1", "nav_msgs/Path", "paths", 0.5, None),
    ("/global_path2", "nav_msgs/Path", "paths", 0.5, None),
    ("/local_path1", "nav_msgs/Path", "paths", 2, 2.0),
    ("/local_path2", "nav_msgs/Path", "paths", 2, 2.0),
    ("/selected_path", "nav_msgs/Path", "paths", 5, 1.0),
    # Camera
    ("/traffic_cam/image_raw", "sensor_msgs/Image", "camera", 5, 1.0),
]

CSV_FILES = {
    "control": "control.csv",
    "decision": "decision.csv",
    "flags": "flags.csv",
    "obstacles": "obstacles.csv",
    "path_status": "path_status.csv",
    "pose": "pose.csv",
}
