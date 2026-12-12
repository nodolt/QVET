"""Shared acquisition and worker admission rules for radar and GNSS geometry."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from itertools import pairwise

from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.replay.session_reader import SessionEvent

_MAX_POSE_GAP_NS = 250_000_000
_MAX_RADAR_RANGE_M = 500
_MAX_LIDAR_RETURNS = 32_768
_MAX_LIDAR_CLOCK_NS = 25_000_000


def pose_bracket(times: Sequence[int], timestamp: int) -> tuple[int, ...]:
    index = bisect_left(times, timestamp)
    if index < len(times) and times[index] == timestamp:
        return (index,)
    if 0 < index < len(times) and times[index] - times[index - 1] <= _MAX_POSE_GAP_NS:
        return (index - 1, index)
    return ()


def lidar_returns(event: SessionEvent) -> list[tuple[int, tuple[float, float, float]]]:
    points = event.payload["points"]
    if not isinstance(points, list):
        raise TypeError("invalid LiDAR returns")
    returns = []
    for point in points:
        if not isinstance(point, dict):
            raise TypeError("invalid LiDAR return")
        offset, coordinates = point["offset_ns"], point["xyz_mm"]
        if (
            type(offset) is not int
            or not isinstance(coordinates, list)
            or len(coordinates) != 3
        ):
            raise ValueError("invalid LiDAR return geometry")
        x, y, z = coordinates
        if type(x) is not int or type(y) is not int or type(z) is not int:
            raise ValueError("LiDAR coordinates require integer millimetres")
        returns.append((event.log_time_ns + offset, (x / 1000, y / 1000, z / 1000)))
    return returns


def validate_capture_geometry(
    events: Sequence[SessionEvent],
    *,
    radar_sensor_id: str | None = None,
    lidar_sensor_id: str | None = None,
) -> list[tuple[int, MobilePoseV1]]:
    """Return ordered GNSS poses if all radar samples have trusted pose support."""
    poses = [
        (event.log_time_ns, MobilePoseV1.from_dict(event.payload))
        for event in events
        if event.topic == "/qvet/gnss"
    ]
    if (
        len(poses) < 2
        or any(right[0] <= left[0] for left, right in pairwise(poses))
        or any(
            pose.utc_ns != timestamp
            or not pose.utc_confidence
            or pose.utc_uncertainty_ns is None
            or pose.utc_uncertainty_ns > _MAX_POSE_GAP_NS
            or pose.position_confidence <= 0
            for timestamp, pose in poses
        )
    ):
        raise ValueError("capture requires ordered, synchronized GNSS positions")

    times = [timestamp for timestamp, _ in poses]
    observed_sensor = radar_sensor_id
    previous_sensor_time = -1
    for event in events:
        if event.topic != "/qvet/radar":
            continue
        observation = event.payload["observation"]
        frame = event.payload["radar_frame"]
        if not isinstance(observation, dict) or not isinstance(frame, dict):
            raise TypeError("invalid radar payload")
        if observed_sensor is None and isinstance(frame["sensor_id"], str):
            observed_sensor = frame["sensor_id"]
        sensor_time = frame["sensor_time_ns"]
        if (
            observation["time_ns"] != event.log_time_ns
            or observation["sensor_id"] != observed_sensor
            or frame["sensor_id"] != observed_sensor
            or type(sensor_time) is not int
            or sensor_time <= previous_sensor_time
        ):
            raise ValueError(
                "radar payload does not match the calibrated sensor clock or identity"
            )
        previous_sensor_time = sensor_time
        points = frame["points"]
        if not isinstance(points, list) or any(
            not isinstance(point, dict)
            or any(
                not isinstance(value, (int, float)) or abs(value) > _MAX_RADAR_RANGE_M
                for value in (point["x_m"], point["y_m"], point["z_m"])
            )
            for point in points
        ):
            raise ValueError("radar points exceed the supported coordinate bounds")
        if not pose_bracket(times, event.log_time_ns):
            raise ValueError("radar measurement has no synchronized GNSS bracket")
    if previous_sensor_time < 0:
        raise ValueError("capture requires radar observations")
    lidar = [event for event in events if event.topic == "/qvet/lidar"]
    if lidar_sensor_id is not None and not lidar:
        raise ValueError("configured LiDAR is missing from the capture")
    if lidar:
        research = any(
            event.topic == "/qvet/device_config"
            and event.payload.get("capture_profile") == "RAW_BENCH"
            and event.payload.get("source_dataset") is not None
            for event in events
        )
        _validate_lidar(lidar, times, lidar_sensor_id, allow_unknown_clock=research)
        _validate_imu(events, times)
    return poses


def _validate_lidar(
    events: Sequence[SessionEvent],
    times: Sequence[int],
    sensor_id: str | None,
    *,
    allow_unknown_clock: bool,
) -> None:
    expected = sensor_id or events[0].payload["sensor_id"]
    previous_seq = previous_time = -1
    returns = 0
    for event in events:
        sequence = event.payload["frame_seq"]
        uncertainty = event.payload["clock_uncertainty_ns"]
        known_clock = (
            type(uncertainty) is int and 0 <= uncertainty <= _MAX_LIDAR_CLOCK_NS
        )
        if (
            type(sequence) is not int
            or sequence <= previous_seq
            or event.log_time_ns <= previous_time
            or event.payload["utc_ns"] != event.log_time_ns
            or event.payload["sensor_id"] != expected
            or not (known_clock or (allow_unknown_clock and uncertainty is None))
        ):
            raise ValueError(
                "LiDAR frame has incompatible time, sequence or sensor identity"
            )
        points = lidar_returns(event)
        returns += len(points)
        if returns > _MAX_LIDAR_RETURNS or any(
            not pose_bracket(times, timestamp) for timestamp, _ in points
        ):
            raise ValueError(
                "LiDAR returns exceed limits or lack a synchronized GNSS bracket"
            )
        previous_seq, previous_time = sequence, event.log_time_ns


def _validate_imu(events: Sequence[SessionEvent], times: Sequence[int]) -> None:
    previous_seq = previous_clock = previous_utc = -1
    for event in events:
        if event.topic != "/qvet/imu":
            continue
        sequence = event.payload["seq"]
        clock = event.payload["device_monotonic_ns"]
        if (
            type(sequence) is not int
            or type(clock) is not int
            or sequence <= previous_seq
            or clock <= previous_clock
            or event.log_time_ns <= previous_utc
            or event.payload["utc_ns"] != event.log_time_ns
            or not times[0] <= event.log_time_ns <= times[-1]
        ):
            raise ValueError("raw IMU samples lack a synchronized, monotonic clock")
        previous_seq, previous_clock, previous_utc = sequence, clock, event.log_time_ns
