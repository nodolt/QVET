"""Deterministic time alignment and interpolation for mobile poses."""

from __future__ import annotations

import math
from dataclasses import dataclass

from qvet_autonomy.contracts.mobile_pose import MobilePoseV1, Quaternion, Vector3


@dataclass(frozen=True, slots=True)
class InterpolatedPose:
    time_ns: int
    lat_deg: float
    lon_deg: float
    alt_m: float
    orientation_enu_xyzw: Quaternion
    velocity_enu_mps: Vector3
    confidence: float


def interpolate_pose(
    poses: tuple[MobilePoseV1, ...], target_time_ns: int
) -> InterpolatedPose:
    """Interpolate a complete pose and clamp requests outside the sample range."""

    if target_time_ns < 0:
        raise ValueError("target_time_ns must be non-negative")
    if not poses:
        raise ValueError("pose interpolation requires at least one pose")
    samples = tuple((_pose_time_ns(pose), pose) for pose in poses)
    if any(
        samples[index][0] >= samples[index + 1][0]
        for index in range(len(samples) - 1)
    ):
        raise ValueError("pose timestamps must be strictly increasing")
    if target_time_ns <= samples[0][0]:
        return _from_sample(target_time_ns, samples[0][1])
    if target_time_ns >= samples[-1][0]:
        return _from_sample(target_time_ns, samples[-1][1])
    for index in range(len(samples) - 1):
        start_time_ns, start = samples[index]
        end_time_ns, end = samples[index + 1]
        if start_time_ns <= target_time_ns <= end_time_ns:
            ratio = (target_time_ns - start_time_ns) / (
                end_time_ns - start_time_ns
            )
            return _interpolate_pair(start, end, target_time_ns, ratio)
    raise RuntimeError("pose interpolation interval was not found")


def _pose_time_ns(pose: MobilePoseV1) -> int:
    return pose.utc_ns if pose.utc_ns is not None else pose.device_monotonic_ns


def _from_sample(target_time_ns: int, pose: MobilePoseV1) -> InterpolatedPose:
    lat_deg, lon_deg, alt_m, orientation, velocity = _complete_pose_values(pose)
    return InterpolatedPose(
        time_ns=target_time_ns,
        lat_deg=lat_deg,
        lon_deg=lon_deg,
        alt_m=alt_m,
        orientation_enu_xyzw=orientation,
        velocity_enu_mps=velocity,
        confidence=_pose_confidence(pose),
    )


def _interpolate_pair(
    start: MobilePoseV1,
    end: MobilePoseV1,
    target_time_ns: int,
    ratio: float,
) -> InterpolatedPose:
    start_lat, start_lon, start_alt, start_orientation, start_velocity = (
        _complete_pose_values(start)
    )
    end_lat, end_lon, end_alt, end_orientation, end_velocity = (
        _complete_pose_values(end)
    )
    return InterpolatedPose(
        time_ns=target_time_ns,
        lat_deg=_lerp(start_lat, end_lat, ratio),
        lon_deg=_lerp(start_lon, end_lon, ratio),
        alt_m=_lerp(start_alt, end_alt, ratio),
        orientation_enu_xyzw=_slerp(
            start_orientation, end_orientation, ratio
        ),
        velocity_enu_mps=(
            _lerp(start_velocity[0], end_velocity[0], ratio),
            _lerp(start_velocity[1], end_velocity[1], ratio),
            _lerp(start_velocity[2], end_velocity[2], ratio),
        ),
        confidence=_lerp(_pose_confidence(start), _pose_confidence(end), ratio),
    )


def _complete_pose_values(
    pose: MobilePoseV1,
) -> tuple[float, float, float, Quaternion, Vector3]:
    if (
        pose.lat_deg is None
        or pose.lon_deg is None
        or pose.alt_m is None
        or pose.orientation_enu_xyzw is None
        or pose.velocity_enu_mps is None
    ):
        raise ValueError("localization requires complete position, orientation, and velocity")
    return (
        pose.lat_deg,
        pose.lon_deg,
        pose.alt_m,
        pose.orientation_enu_xyzw,
        pose.velocity_enu_mps,
    )


def _pose_confidence(pose: MobilePoseV1) -> float:
    return min(
        pose.position_confidence,
        pose.orientation_confidence,
        pose.velocity_confidence,
        pose.utc_confidence,
    )


def _lerp(start: float, end: float, ratio: float) -> float:
    return start + (end - start) * ratio


def _slerp(start: Quaternion, end: Quaternion, ratio: float) -> Quaternion:
    dot = sum(left * right for left, right in zip(start, end))
    adjusted_end: Quaternion = end
    if dot < 0.0:
        adjusted_end = (-end[0], -end[1], -end[2], -end[3])
        dot = -dot
    bounded_dot = min(max(dot, -1.0), 1.0)
    if bounded_dot > 0.9995:
        blended = tuple(
            _lerp(start[index], adjusted_end[index], ratio) for index in range(4)
        )
        return _normalize_quaternion(blended)
    angle = math.acos(bounded_dot)
    sin_angle = math.sin(angle)
    start_weight = math.sin((1.0 - ratio) * angle) / sin_angle
    end_weight = math.sin(ratio * angle) / sin_angle
    return _normalize_quaternion(
        tuple(
            start_weight * start[index] + end_weight * adjusted_end[index]
            for index in range(4)
        )
    )


def _normalize_quaternion(values: tuple[float, ...]) -> Quaternion:
    if len(values) != 4:
        raise ValueError("quaternion must contain four components")
    magnitude = math.sqrt(sum(value * value for value in values))
    if magnitude == 0.0:
        raise ValueError("quaternion magnitude must be positive")
    return (
        values[0] / magnitude,
        values[1] / magnitude,
        values[2] / magnitude,
        values[3] / magnitude,
    )
