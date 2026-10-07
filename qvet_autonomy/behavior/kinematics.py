"""Deterministic kinematic analysis for privacy-safe mobile trajectories."""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass

from qvet_autonomy.contracts.mobile_pose import MobilePoseV1, Quaternion, Vector3
from qvet_autonomy.localization.geo import wgs84_to_enu
from qvet_autonomy.localization.pose import InterpolatedPose

PoseSample = MobilePoseV1 | InterpolatedPose


@dataclass(frozen=True, slots=True)
class KinematicSample:
    time_ns: int
    position_enu_m: Vector3
    speed_mps: float
    longitudinal_accel_mps2: float
    lateral_accel_mps2: float
    yaw_rad: float
    yaw_rate_rps: float
    confidence: float


def compute_kinematics(poses: Sequence[PoseSample]) -> tuple[KinematicSample, ...]:
    """Project poses to local ENU and derive smoothed motion quantities."""

    if len(poses) < 2:
        raise ValueError("kinematic analysis requires at least two poses")
    normalized = tuple(_normalize_pose(pose) for pose in poses)
    times_ns = tuple(sample[0] for sample in normalized)
    if any(
        times_ns[index] >= times_ns[index + 1]
        for index in range(len(times_ns) - 1)
    ):
        raise ValueError("pose timestamps must be strictly increasing")
    origin_lat, origin_lon, origin_alt = normalized[0][1:4]
    positions = tuple(
        wgs84_to_enu(
            sample[1],
            sample[2],
            sample[3],
            origin_lat,
            origin_lon,
            origin_alt,
        )
        for sample in normalized
    )
    speeds = _median_smooth(
        tuple(math.hypot(sample[5][0], sample[5][1]) for sample in normalized)
    )
    yaws = _unwrap_angles(tuple(_yaw_from_quaternion(sample[4]) for sample in normalized))
    smoothed_yaws = _median_smooth(yaws)
    accelerations = _differentiate(speeds, times_ns)
    yaw_rates = _differentiate(smoothed_yaws, times_ns)
    return tuple(
        KinematicSample(
            time_ns=times_ns[index],
            position_enu_m=positions[index],
            speed_mps=speeds[index],
            longitudinal_accel_mps2=accelerations[index],
            lateral_accel_mps2=speeds[index] * yaw_rates[index],
            yaw_rad=smoothed_yaws[index],
            yaw_rate_rps=yaw_rates[index],
            confidence=normalized[index][6],
        )
        for index in range(len(normalized))
    )


def _normalize_pose(
    pose: PoseSample,
) -> tuple[int, float, float, float, Quaternion, Vector3, float]:
    if isinstance(pose, InterpolatedPose):
        return (
            pose.time_ns,
            pose.lat_deg,
            pose.lon_deg,
            pose.alt_m,
            pose.orientation_enu_xyzw,
            pose.velocity_enu_mps,
            pose.confidence,
        )
    if (
        pose.lat_deg is None
        or pose.lon_deg is None
        or pose.alt_m is None
        or pose.orientation_enu_xyzw is None
        or pose.velocity_enu_mps is None
    ):
        raise ValueError("behavior extraction requires complete pose samples")
    time_ns = pose.utc_ns if pose.utc_ns is not None else pose.device_monotonic_ns
    confidence = min(
        pose.position_confidence,
        pose.orientation_confidence,
        pose.velocity_confidence,
        pose.utc_confidence if pose.utc_ns is not None else 1.0,
    )
    return (
        time_ns,
        pose.lat_deg,
        pose.lon_deg,
        pose.alt_m,
        pose.orientation_enu_xyzw,
        pose.velocity_enu_mps,
        confidence,
    )


def _median_smooth(values: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(
        float(statistics.median(values[max(0, index - 1) : index + 2]))
        for index in range(len(values))
    )


def _differentiate(
    values: tuple[float, ...], times_ns: tuple[int, ...]
) -> tuple[float, ...]:
    derivatives: list[float] = []
    last_index = len(values) - 1
    for index in range(len(values)):
        start = max(0, index - 1)
        end = min(last_index, index + 1)
        elapsed_s = (times_ns[end] - times_ns[start]) / 1_000_000_000.0
        if elapsed_s <= 0.0:
            raise ValueError("pose timestamps must be strictly increasing")
        derivatives.append((values[end] - values[start]) / elapsed_s)
    return tuple(derivatives)


def _yaw_from_quaternion(quaternion: Quaternion) -> float:
    qx, qy, qz, qw = quaternion
    sin_yaw = 2.0 * (qw * qz + qx * qy)
    cos_yaw = 1.0 - 2.0 * (qy * qy + qz * qz)
    return math.atan2(sin_yaw, cos_yaw)


def _unwrap_angles(values: tuple[float, ...]) -> tuple[float, ...]:
    unwrapped = [values[0]]
    for value in values[1:]:
        delta = value - unwrapped[-1]
        while delta > math.pi:
            value -= 2.0 * math.pi
            delta = value - unwrapped[-1]
        while delta < -math.pi:
            value += 2.0 * math.pi
            delta = value - unwrapped[-1]
        unwrapped.append(value)
    return tuple(unwrapped)
