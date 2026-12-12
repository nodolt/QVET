"""Causal short-horizon IMU motion at signed sensor acquisition times."""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Sequence
from math import cos, sin
from typing import Literal, TypedDict

import numpy as np
from numpy.typing import NDArray

from qvet_autonomy.contracts._base import JsonValue
from qvet_autonomy.contracts.mobile_pose import MobilePoseV1, Vector3
from qvet_autonomy.perception.static_landmarks import RigidTransform
from qvet_autonomy.replay.session_reader import SessionEvent

MAX_GAP_NS = 40_000_000
MAX_HORIZON_NS = 3_000_000_000
GRAVITY_MPS2 = 9.80665
Matrix = NDArray[np.float64]


class MotionEstimate(TypedDict):
    timestamp_ns: str
    modalities: list[str]
    status: Literal["estimated", "imu_gap", "no_initial_pose", "horizon_exceeded"]
    vehicle_displacement_enu_m: list[float] | None
    vehicle_velocity_enu_mps: list[float] | None


class CaptureMotion(TypedDict):
    schema: str
    initial_pose_ns: str | None
    imu_samples: int
    maximum_imu_gap_ns: int
    covariance_m2: None
    estimates: list[MotionEstimate]


def rotation_increment(vector: Matrix) -> Matrix:
    angle = float(np.linalg.norm(vector))
    if angle == 0.0:
        return np.eye(3, dtype=np.float64)
    x, y, z = vector / angle
    skew = np.array(((0, -z, y), (z, 0, -x), (-y, x, 0)), dtype=np.float64)
    return np.eye(3) + sin(angle) * skew + (1 - cos(angle)) * (skew @ skew)


def advance_imu(
    position: Matrix,
    velocity: Matrix,
    orientation: Matrix,
    force: Matrix,
    gyro: Matrix,
    dt: float,
) -> tuple[Matrix, Matrix, Matrix]:
    middle = orientation @ rotation_increment(gyro * (dt / 2))
    acceleration = middle @ force - np.array((0, 0, GRAVITY_MPS2))
    return (
        position + velocity * dt + acceleration * (0.5 * dt**2),
        velocity + acceleration * dt,
        orientation @ rotation_increment(gyro * dt),
    )


def _rotation(transform: RigidTransform) -> Matrix:
    basis: tuple[Vector3, ...] = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    return np.asarray([transform.rotate_vector(axis) for axis in basis]).T


def _vector(value: JsonValue) -> Matrix:
    if (
        not isinstance(value, list)
        or len(value) != 3
        or any(type(component) not in (int, float) for component in value)
    ):
        raise ValueError("invalid causal DMU41 vector")
    vector = np.asarray(value, dtype=np.float64)
    if not np.isfinite(vector).all():
        raise ValueError("nonfinite DMU41 vector")
    return vector


def estimate_capture_motion(
    events: Sequence[SessionEvent],
    poses: Sequence[tuple[int, MobilePoseV1]],
    device_to_vehicle: RigidTransform,
) -> CaptureMotion:
    """Use one published pose for initialization; never re-anchor during the clip."""
    epochs: dict[int, set[str]] = {}
    imu: dict[int, tuple[Matrix, Matrix]] = {}
    for event in events:
        if event.topic in ("/qvet/radar", "/qvet/lidar"):
            epochs.setdefault(event.log_time_ns, set()).add(event.topic.split("/")[-1])
        elif event.topic == "/qvet/imu":
            force = _vector(event.payload["acceleration_mps2"])
            gyro = _vector(event.payload["angular_velocity_rps"])
            if (
                event.payload["utc_ns"] != event.log_time_ns
                or event.payload["coordinate_frame"] != "device_body"
                or event.publish_time_ns > event.log_time_ns
                or (imu and event.log_time_ns <= next(reversed(imu)))
                or np.linalg.norm(force) > 80
                or np.linalg.norm(gyro) > 20
            ):
                raise ValueError("invalid causal DMU41 sample")
            imu[event.log_time_ns] = (force, gyro)

    stamps = list(imu)
    seed = None
    if epochs and stamps:
        first_epoch = min(epochs)
        for stamp, pose in poses:
            if stamp > first_epoch:
                break
            index = bisect_right(stamps, stamp) - 1
            if (
                index >= 0
                and stamp - stamps[index] <= MAX_GAP_NS
                and pose.orientation_enu_xyzw is not None
                and pose.velocity_enu_mps is not None
            ):
                seed = (stamp, pose, index)
                break

    rows: list[MotionEstimate] = []
    initial_ns: int | None = None
    timeline = sorted(epochs)
    if seed is not None:
        initial_ns, anchor, index = seed
        assert anchor.orientation_enu_xyzw is not None
        assert anchor.velocity_enu_mps is not None
        r = _rotation(
            RigidTransform(rotation_xyzw=anchor.orientation_enu_xyzw)
        ) @ _rotation(device_to_vehicle)
        lever = -_rotation(device_to_vehicle).T @ np.array(
            device_to_vehicle.translation_xyz_m
        )
        sample_ns = stamps[index]
        force, gyro = imu[sample_ns]
        v = np.array(anchor.velocity_enu_mps) - r @ np.cross(gyro, lever)
        p = -(r @ lever)
        previous_ns = initial_ns
        lost = False
        index += 1
        for stamp in timeline:
            row: MotionEstimate = {
                "timestamp_ns": str(stamp),
                "modalities": sorted(epochs[stamp]),
                "status": "horizon_exceeded",
                "vehicle_displacement_enu_m": None,
                "vehicle_velocity_enu_mps": None,
            }
            rows.append(row)
            if stamp - initial_ns > MAX_HORIZON_NS:
                continue
            while not lost and previous_ns < stamp:
                end = min(stamp, stamps[index]) if index < len(stamps) else stamp
                if end - sample_ns > MAX_GAP_NS:
                    lost = True
                    break
                dt = (end - previous_ns) / 1e9
                p, v, r = advance_imu(p, v, r, force, gyro, dt)
                previous_ns = end
                if index < len(stamps) and end == stamps[index]:
                    sample_ns = end
                    force, gyro = imu[end]
                    index += 1
            row["status"] = "imu_gap" if lost else "estimated"
            if not lost:
                row["vehicle_displacement_enu_m"] = (p + r @ lever).tolist()
                row["vehicle_velocity_enu_mps"] = (
                    v + r @ np.cross(gyro, lever)
                ).tolist()
    else:
        rows = [
            {
                "timestamp_ns": str(stamp),
                "modalities": sorted(epochs[stamp]),
                "status": "no_initial_pose",
                "vehicle_displacement_enu_m": None,
                "vehicle_velocity_enu_mps": None,
            }
            for stamp in timeline
        ]
    return {
        "schema": "qvet.dmu41_short_horizon/1",
        "initial_pose_ns": str(initial_ns) if initial_ns is not None else None,
        "imu_samples": len(imu),
        "maximum_imu_gap_ns": MAX_GAP_NS,
        "covariance_m2": None,
        "estimates": rows,
    }
