"""Shared acquisition and worker admission rules for radar and GNSS geometry."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from itertools import pairwise

from qvet_autonomy.contracts.mobile_pose import MobilePoseV1
from qvet_autonomy.replay.session_reader import SessionEvent

_MAX_POSE_GAP_NS = 250_000_000
_MAX_RADAR_RANGE_M = 500


def validate_capture_geometry(
    events: Sequence[SessionEvent], *, radar_sensor_id: str | None = None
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
        index = bisect_left(times, event.log_time_ns)
        if index < len(times) and times[index] == event.log_time_ns:
            continue
        if (
            not 0 < index < len(times)
            or times[index] - times[index - 1] > _MAX_POSE_GAP_NS
        ):
            raise ValueError("radar measurement has no synchronized GNSS bracket")
    if previous_sensor_time < 0:
        raise ValueError("capture requires radar observations")
    return poses
