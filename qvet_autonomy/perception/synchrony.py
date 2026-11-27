"""Bounded motion compensation and planar cross-sensor support."""

from __future__ import annotations

from itertools import pairwise

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation, Slerp

Points = NDArray[np.float64]
Times = NDArray[np.int64]
FramePair = tuple[int | None, int | None]


def validate_transform(transform: Points) -> None:
    if (
        transform.shape != (4, 4)
        or not np.isfinite(transform).all()
        or not np.array_equal(transform[3], [0, 0, 0, 1])
    ):
        raise ValueError("invalid rigid transform")
    rotation = transform[:3, :3]
    if not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5) or not np.isclose(
        np.linalg.det(rotation), 1, atol=1e-5
    ):
        raise ValueError("rotation must be right-handed and orthonormal")


class PoseWindow:
    def __init__(
        self,
        times_ns: Times,
        world_from_reference: Points,
        *,
        max_gap_ns: int = 150_000_000,
    ) -> None:
        if (
            times_ns.ndim != 1
            or times_ns.dtype != np.int64
            or len(times_ns) < 2
            or world_from_reference.shape != (len(times_ns), 4, 4)
            or type(max_gap_ns) is not int
            or max_gap_ns <= 0
        ):
            raise ValueError("at least two poses and a positive gap bound are required")
        matrices = world_from_reference.copy()
        for pose in matrices:
            validate_transform(pose)
        self._times = times_ns.copy()
        if self._times[0] <= 0 or np.any(np.diff(self._times) <= 0):
            raise ValueError("pose timestamps must increase")
        self._origin_ns = int(self._times[0])
        self._ticks = (self._times - self._origin_ns) / 1e9
        self._rotations = Slerp(self._ticks, Rotation.from_matrix(matrices[:, :3, :3]))
        self._positions = matrices[:, :3, 3]
        self._max_gap_ns = max_gap_ns

    def project(
        self, times_ns: Times, xyz_m: Points, reference_from_sensor: Points
    ) -> Points:
        validate_transform(reference_from_sensor)
        if (
            times_ns.ndim != 1
            or times_ns.dtype != np.int64
            or xyz_m.shape != (len(times_ns), 3)
            or not np.isfinite(xyz_m).all()
        ):
            raise ValueError("invalid timed point observations")
        if not len(times_ns):
            return np.empty((0, 3))
        if np.min(times_ns) < self._times[0] or np.max(times_ns) > self._times[-1]:
            raise ValueError("pose extrapolation is not permitted")
        unique, inverse = np.unique(times_ns, return_inverse=True)
        bracket = np.searchsorted(self._times, unique, side="left")
        left = np.maximum(bracket - 1, 0)
        if np.any(
            (self._times[bracket] != unique)
            & (self._times[bracket] - self._times[left] > self._max_gap_ns)
        ):
            raise ValueError("pose gap exceeds interpolation bound")
        ticks = (unique - self._origin_ns) / 1e9
        from_sensor = (
            xyz_m @ reference_from_sensor[:3, :3].T + reference_from_sensor[:3, 3]
        )
        rotations = self._rotations(ticks).as_matrix()
        positions = np.column_stack(
            [np.interp(ticks, self._ticks, self._positions[:, i]) for i in range(3)]
        )
        points: Points = (
            np.einsum("nij,nj->ni", rotations[inverse], from_sensor)
            + positions[inverse]
        )
        return points


def match_frames(
    radar_ns: tuple[int, ...], lidar_ns: tuple[int, ...], *, tolerance_ns: int
) -> tuple[FramePair, ...]:
    """Associate at most one scan per modality and retain all unmatched scans."""
    if type(tolerance_ns) is not int or tolerance_ns <= 0:
        raise ValueError("positive integer scan tolerance required")
    for times in (radar_ns, lidar_ns):
        if any(type(t) is not int or not 0 < t < 2**63 for t in times) or any(
            a >= b for a, b in pairwise(times)
        ):
            raise ValueError("scan timestamps must be increasing nanosecond integers")
    if max(len(radar_ns), len(lidar_ns)) > 512:
        raise ValueError("associate scans in windows of at most 512 per sensor")
    distance = np.abs(np.array(radar_ns, dtype=np.int64)[:, None] - lidar_ns)
    n = len(radar_ns)
    cost = np.concatenate(
        (
            np.where(distance <= tolerance_ns, distance / tolerance_ns, np.inf),
            np.full((n, n), n + 1.0),
        ),
        axis=1,
    )
    rows, cols = linear_sum_assignment(cost)
    matches = {i: j for i, j in zip(rows, cols) if j < len(lidar_ns)}
    used = set(matches.values())
    pairs: list[FramePair] = [
        (time, lidar_ns[matches[i]] if i in matches else None)
        for i, time in enumerate(radar_ns)
    ]
    pairs.extend((None, time) for j, time in enumerate(lidar_ns) if j not in used)
    return tuple(sorted(pairs, key=lambda pair: min(t for t in pair if t is not None)))


def planar_support(radar: Points, lidar: Points, *, radius_m: float) -> Times:
    """Index LiDAR support for each radar return; this does not infer radar height."""
    if not np.isfinite(radius_m) or radius_m <= 0:
        raise ValueError("positive support radius required")
    for points in (radar, lidar):
        if points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all():
            raise ValueError("finite point arrays must have shape (N, 3)")
    if len(lidar) == 0:
        return np.full(len(radar), -1, dtype=np.int64)
    _, index = cKDTree(lidar[:, :2]).query(radar[:, :2], distance_upper_bound=radius_m)
    result: Times = np.where(index == len(lidar), -1, index).astype(np.int64)
    return result
