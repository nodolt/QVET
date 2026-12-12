"""Bounded planar evidence from measured radar and LiDAR returns, not free space."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from math import floor

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.ingest.capture_geometry import lidar_returns, pose_bracket
from qvet_autonomy.localization.geo import wgs84_to_enu
from qvet_autonomy.localization.pose import interpolate_pose
from qvet_autonomy.perception.static_landmarks import RigidTransform
from qvet_autonomy.replay.session_reader import SessionEvent

_CELL_M = 1.5
_MAX_SKEW_NS = 125_000_000
Cell = tuple[int, int]


def planar_support(
    events: Sequence[SessionEvent],
    poses: Sequence[tuple[int, MobilePoseV1]],
    *,
    origin: tuple[float, float, float],
    radar_to_device: RigidTransform,
    lidar_to_device: RigidTransform,
    device_to_vehicle: RigidTransform,
) -> dict[str, JsonValue]:
    """Count positive sensor support with a bounded time window and full extrinsics."""
    times = [stamp for stamp, _ in poses]

    def vehicle_to_enu(stamp: int) -> RigidTransform:
        bracket = pose_bracket(times, stamp)
        if not bracket:
            raise ValueError("multisensor return lacks pose support")
        pose = interpolate_pose(tuple(poses[i][1] for i in bracket), stamp)
        return RigidTransform(
            wgs84_to_enu(pose.lat_deg, pose.lon_deg, pose.alt_m, *origin),
            pose.orientation_enu_xyzw,
        )

    def project(
        point: tuple[float, float, float],
        sensor_to_device: RigidTransform,
        transform: RigidTransform,
    ) -> Cell:
        x, y, _ = transform.apply_point(
            device_to_vehicle.apply_point(sensor_to_device.apply_point(point))
        )
        return floor(x / _CELL_M), floor(y / _CELL_M)

    radar: dict[Cell, list[int]] = {}
    for event in events:
        if event.topic != "/qvet/radar":
            continue
        frame = event.payload["radar_frame"]
        if not isinstance(frame, dict) or not isinstance(frame["points"], list):
            raise TypeError("invalid radar points")
        pose = vehicle_to_enu(event.log_time_ns)
        cells = set()
        for point in frame["points"]:
            if not isinstance(point, dict):
                raise TypeError("invalid radar point")
            x, y = point["x_m"], point["y_m"]
            if not isinstance(x, (int, float)) or not isinstance(y, (int, float)):
                raise TypeError("invalid radar point geometry")
            if 9 <= x * x + y * y <= 3600:
                cells.add(project((x, y, 0.0), radar_to_device, pose))
        for cell in cells:
            radar.setdefault(cell, []).append(event.log_time_ns)

    lidar: set[Cell] = set()
    joint: set[Cell] = set()
    for event in events:
        if event.topic != "/qvet/lidar":
            continue
        for stamp, lidar_point in lidar_returns(event):
            lidar_x, lidar_y, _ = lidar_point
            if not 9 <= lidar_x * lidar_x + lidar_y * lidar_y <= 3600:
                continue
            cell = project(lidar_point, lidar_to_device, vehicle_to_enu(stamp))
            lidar.add(cell)
            radar_times = radar.get(cell, [])
            index = bisect_left(radar_times, stamp - _MAX_SKEW_NS)
            if index < len(radar_times) and radar_times[index] <= stamp + _MAX_SKEW_NS:
                joint.add(cell)
    return {
        "schema": "qvet.planar_support/1",
        "cell_size_mm": 1500,
        "maximum_pair_skew_ns": _MAX_SKEW_NS,
        "radar_positive_cells": len(radar),
        "lidar_positive_cells": len(lidar),
        "joint_positive_cells": len(joint),
        "shared_cells_without_time_agreement": len(radar.keys() & lidar) - len(joint),
        "raw_imu_samples": sum(event.topic == "/qvet/imu" for event in events),
    }
