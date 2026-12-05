"""Causal prior corrections for a shared, independently estimated odometry path."""

from __future__ import annotations

from importlib import import_module
from math import atan2, cos, sin

import numpy as np
from scipy.spatial import cKDTree

from qvet_autonomy.world.localization_prior import LocalizationPrior, Points


def yaw(pose: Points) -> float:
    return atan2(float(pose[1, 0]), float(pose[0, 0]))


def angle_difference(a: float, b: float) -> float:
    return atan2(sin(a - b), cos(a - b))


def project(points: Points, pose: Points) -> Points:
    dims = points.shape[1]
    return points @ pose[:dims, :dims].T + pose[:dims, 3]


def radar_alignment(target: Points, source: Points, initial: Points) -> Points | None:
    """Trimmed planar ICP with association, spatial-support and correction gates."""
    if len(target) < 40 or len(source) < 40:
        return None
    tree = cKDTree(target)
    estimate = initial.copy()
    # Radar plane coordinates retain their LiDAR-mount XY offset; no radar
    # elevation or inferred Doppler enters this registration.
    track = source @ initial[:2, :2].T + initial[:2, 3]
    before = _radar_score(tree, track)
    if before is None:
        return None
    for _ in range(12):
        dist, neighbors = tree.query(track)
        accepted = dist < 1.4
        if np.count_nonzero(accepted) < max(40, len(source) * 0.4):
            return None
        x, y = track[accepted], target[neighbors[accepted]]
        cx, cy = x.mean(axis=0), y.mean(axis=0)
        u, rank, vt = np.linalg.svd((x - cx).T @ (y - cy))
        if rank[1] < 20 or rank[1] < rank[0] * 0.06:
            return None
        vt[1] *= np.linalg.det(u @ vt)
        rotation = vt.T @ u.T
        shift = cy - rotation @ cx
        estimate[:2, :3] = rotation @ estimate[:2, :3]
        estimate[:2, 3] = rotation @ estimate[:2, 3] + shift
        track = track @ rotation.T + shift
        if np.linalg.norm(cy - cx) < 0.005:
            break
    after = _radar_score(tree, track)
    if (
        after is None
        or after > before * 0.95
        or np.linalg.norm(estimate[:2, 3] - initial[:2, 3]) > 1.5
        or abs(angle_difference(yaw(estimate), yaw(initial))) > 0.10
    ):
        return None
    return estimate


def _radar_score(tree: cKDTree, points: Points) -> float | None:
    dist, _ = tree.query(points)
    if np.count_nonzero(dist < 1.4) < max(40, len(points) * 0.4):
        return None
    return float(np.mean(np.minimum(dist, 1.4) ** 2))


class CorridorMatcher:
    def __init__(self, prior: LocalizationPrior) -> None:
        self._gicp = import_module("small_gicp")
        lidar = prior.rows[prior.rows["modality"] == 0]
        if len(lidar) < 100:
            raise ValueError("corridor has insufficient LiDAR geometry")
        target = np.column_stack([lidar[axis] for axis in ("x_m", "y_m", "z_m")])
        self._target, self._tree = self._gicp.preprocess_points(target, 0.4)
        self._prior = prior

    def lidar(self, source: Points, prediction: Points) -> Points | None:
        if len(source) < 100:
            return None
        cloud, _ = self._gicp.preprocess_points(source, 0.5)
        result = self._gicp.align(
            self._target,
            cloud,
            self._tree,
            prediction,
            max_correspondence_distance=2.0,
            max_iterations=20,
        )
        pose: Points = np.asarray(result.T_target_source, dtype=np.float64)
        if (
            not result.converged
            or not np.isfinite(pose).all()
            or result.num_inliers < max(80, cloud.size() * 0.35)
            or np.linalg.norm(pose[:3, 3] - prediction[:3, 3]) > 2.5
            or abs(angle_difference(yaw(pose), yaw(prediction))) > 0.12
        ):
            return None
        return pose

    def radar(self, source: Points, prediction: Points) -> Points | None:
        center = (float(prediction[0, 3]), float(prediction[1, 3]))
        rows = self._prior.query(center, 50.0, modality="radar")
        target = np.column_stack((rows["x_m"], rows["y_m"])).astype(np.float64)
        return radar_alignment(target, source, prediction)
