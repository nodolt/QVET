"""Typed original Boreas Velodyne observations and sensor poses."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from math import cos, sin

import numpy as np
from numpy.typing import NDArray

Points = NDArray[np.float64]


@dataclass(frozen=True, slots=True)
class LidarSweep:
    timestamp_ns: int
    xyz_m: Points
    relative_seconds: Points
    radial_velocity_mps: None = field(default=None, init=False)


@dataclass(frozen=True, slots=True)
class LidarPose:
    timestamp_us: int
    world_from_sensor: Points

    def project(self, points: Points) -> Points:
        return points @ self.world_from_sensor[:3, :3].T + self.world_from_sensor[:3, 3]


def decode_sweep(raw: bytes, timestamp_us: int) -> LidarSweep:
    if not raw or len(raw) % 24 or len(raw) > 6 * 1024**2:
        raise ValueError("Boreas scan must contain bounded six-field float32 records")
    if type(timestamp_us) is not int or not 0 < timestamp_us < 2**63 // 1000:
        raise ValueError("invalid LiDAR timestamp")
    columns = np.frombuffer(raw, dtype="<f4").reshape(-1, 6)
    if not np.isfinite(columns).all():
        raise ValueError("non-finite LiDAR return")
    return LidarSweep(
        timestamp_us * 1000,
        columns[:, :3].astype(np.float64),
        columns[:, 5].astype(np.float64),
    )


def read_poses(raw: bytes) -> tuple[LidarPose, ...]:
    poses: list[LidarPose] = []
    reader = csv.DictReader(raw.decode("utf-8").splitlines())
    time_field = next(
        (name for name in ("GPSTime", "ROSTime") if name in (reader.fieldnames or [])),
        None,
    )
    if time_field is None:
        raise ValueError("Boreas pose file lacks a supported microsecond time column")
    for row in reader:
        timestamp = int(row[time_field])
        east, north, height, roll, pitch, heading = (
            float(row[key])
            for key in ("easting", "northing", "altitude", "roll", "pitch", "heading")
        )
        if (
            (poses and poses[-1].timestamp_us >= timestamp)
            or not 0 < timestamp < 2**63 // 1000
            or not np.isfinite((east, north, height, roll, pitch, heading)).all()
        ):
            raise ValueError("invalid or unordered LiDAR reference pose")
        sr, cr, sp, cp, sy, cy = (
            sin(roll),
            cos(roll),
            sin(pitch),
            cos(pitch),
            sin(heading),
            cos(heading),
        )
        roll_matrix = np.array([[1, 0, 0], [0, cr, sr], [0, -sr, cr]])
        pitch_matrix = np.array([[cp, 0, -sp], [0, 1, 0], [sp, 0, cp]])
        heading_matrix = np.array([[cy, sy, 0], [-sy, cy, 0], [0, 0, 1]])
        transform = np.eye(4)
        transform[:3, :3] = roll_matrix @ pitch_matrix @ heading_matrix
        transform[:3, 3] = (east, north, height)
        poses.append(LidarPose(timestamp, transform))
    if not poses:
        raise ValueError("empty Boreas reference poses")
    return tuple(poses)
