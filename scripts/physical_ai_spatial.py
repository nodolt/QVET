"""Registration and odometry experiments for the bounded Boreas replay."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from importlib import import_module

import numpy as np
from kiss_icp.config import KISSConfig
from kiss_icp.kiss_icp import KissICP
from scipy.spatial import cKDTree

from qvet_autonomy.ingest.boreas_lidar import LidarPose, LidarSweep, Points
from qvet_autonomy.world.registration import evaluate_registration

ALIGNMENT_FEATURES = (
    "fit_before_median_m",
    "fit_after_median_m",
    "fit_after_p90_m",
    "fit_overlap_fraction",
    "correction_translation_m",
    "correction_angle_deg",
    "reverse_cycle_translation_m",
    "reverse_cycle_angle_deg",
    "converged_flag",
)


def transform(points: Points, matrix: Points) -> Points:
    return points @ matrix[:3, :3].T + matrix[:3, 3]


def thin(points: Points, cell: float, limit: int) -> Points:
    _, indices = np.unique(np.floor(points / cell), axis=0, return_index=True)
    if len(indices) > limit:
        indices = np.random.default_rng(137).choice(indices, size=limit, replace=False)
    return np.ascontiguousarray(points[indices])


def local_cloud(sweep: LidarSweep, pose: LidarPose, origin: Points) -> Points:
    points = sweep.xyz_m
    radius = np.linalg.norm(points[:, :2], axis=1)
    crop = points[(radius > 3.0) & (radius < 30.0) & (points[:, 2] > -1.5)]
    return thin(pose.project(crop) - origin, 0.50, 1400)


def symmetric_distances(a: Points, b: Points) -> Points:
    return np.concatenate((cKDTree(a).query(b)[0], cKDTree(b).query(a)[0]))


def angle_deg(matrix: Points) -> float:
    return float(
        np.degrees(np.arccos(np.clip((np.trace(matrix[:3, :3]) - 1) / 2, -1, 1)))
    )


@dataclass(frozen=True, slots=True)
class Alignment:
    matrix: Points
    features: tuple[float, ...]
    elapsed_ms: float

    @property
    def fits_safety_gate(self) -> bool:
        return (
            self.features[8] == 1
            and self.features[3] >= 0.30
            and self.features[4] <= 0.75
            and self.features[5] <= 2.0
        )

    @property
    def fits_cycle_gate(self) -> bool:
        return (
            self.fits_safety_gate
            and self.features[6] <= 0.30
            and self.features[7] <= 1.0
        )


def gicp(target: Points, source: Points) -> Alignment:
    align = import_module("small_gicp").align
    started = time.perf_counter()
    forward = align(
        target,
        source,
        registration_type="GICP",
        downsampling_resolution=0.25,
        max_correspondence_distance=1.2,
        num_threads=2,
    )
    reverse = align(
        source,
        target,
        registration_type="GICP",
        downsampling_resolution=0.25,
        max_correspondence_distance=1.2,
        num_threads=2,
    )
    matrix = np.asarray(forward.T_target_source, dtype=np.float64)
    reverse_matrix = np.asarray(reverse.T_target_source, dtype=np.float64)
    for candidate in (matrix, reverse_matrix):
        rotation = candidate[:3, :3]
        if (
            candidate.shape != (4, 4)
            or not np.isfinite(candidate).all()
            or not np.allclose(candidate[3], [0, 0, 0, 1], atol=1e-6)
            or not np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-5)
            or not np.isclose(np.linalg.det(rotation), 1, atol=1e-5)
        ):
            raise ValueError("registration returned an invalid rigid transform")
    closure = reverse_matrix @ matrix
    before = symmetric_distances(target, source)
    after = symmetric_distances(target, transform(source, matrix))
    return Alignment(
        matrix,
        (
            float(np.median(before)),
            float(np.median(after)),
            float(np.quantile(after, 0.90)),
            float(np.mean(after <= 1.0)),
            float(np.linalg.norm(matrix[:3, 3])),
            angle_deg(matrix),
            float(np.linalg.norm(closure[:3, 3])),
            angle_deg(closure),
            float(forward.converged and reverse.converged),
        ),
        (time.perf_counter() - started) * 1000,
    )


def paired_registration(
    a: Points, b: Points, held_a: Points, held_b: Points
) -> tuple[dict[str, object], Alignment]:
    started = time.perf_counter()
    incumbent = evaluate_registration(a, b, held_a, held_b)
    incumbent_ms = (time.perf_counter() - started) * 1000
    candidate = gicp(a, b)
    before = symmetric_distances(held_a, held_b)
    after = symmetric_distances(held_a, transform(held_b, candidate.matrix))
    before_m = float(np.median(before))
    after_m = float(np.median(after))
    p90_before = float(np.quantile(before, 0.9))
    p90_after = float(np.quantile(after, 0.9))
    accepted = (
        candidate.fits_cycle_gate
        and float(np.mean(after <= 1.0)) >= 0.30
        and after_m <= before_m * 0.90
        and p90_after <= p90_before + 0.05
    )
    return {
        "pose_only_symmetric_median_m": before_m,
        "gicp_symmetric_median_m": after_m,
        "pose_only_symmetric_p90_m": p90_before,
        "gicp_symmetric_p90_m": p90_after,
        "gicp_holdout_overlap": float(np.mean(after <= 1.0)),
        "gicp_accepted": accepted,
        "incumbent_directional_before_m": incumbent.baseline_holdout_m,
        "incumbent_directional_after_m": incumbent.corrected_holdout_m,
        "incumbent_accepted": incumbent.accepted,
        "incumbent_reason": incumbent.reason,
        "incumbent_ms": incumbent_ms,
        "gicp_ms": candidate.elapsed_ms,
        "gicp_fit_overlap": candidate.features[3],
        "gicp_directional_after_m": float(
            np.median(cKDTree(held_a).query(transform(held_b, candidate.matrix))[0])
        ),
    }, candidate


def controlled_samples(
    target: Points,
    source: Points,
    seed: int,
) -> tuple[list[tuple[float, ...]], list[int], list[dict[str, float | bool]]]:
    rng = np.random.default_rng(seed)
    features, labels, rows = [], [], []
    for index in range(18):
        scale = (0.05, 0.35, 0.70, 1.60, 2.50, 4.0)[index % 6]
        yaw = float(rng.uniform(-scale, scale)) * np.pi / 180
        sine, cosine = math.sin(yaw), math.cos(yaw)
        fault = np.eye(4)
        fault[:3, :3] = np.array([[cosine, -sine, 0], [sine, cosine, 0], [0, 0, 1]])
        fault[:3, 3] = rng.uniform(-scale, scale, size=3)
        surviving = source
        condition = index // 6
        if condition == 1:
            surviving = source[source[:, 1] <= np.quantile(source[:, 1], 0.40)]
        distorted = transform(surviving, fault)
        if condition == 2:
            clutter = rng.uniform(-12, 12, size=(len(source) // 4, 3))
            distorted = np.concatenate((distorted, clutter))
        candidate = gicp(target, distorted)
        scored = transform(transform(surviving, fault), candidate.matrix)
        error = float(np.median(np.linalg.norm(scored - surviving, axis=1)))
        features.append(candidate.features)
        labels.append(int(error <= 0.35))
        rows.append(
            {
                "known_correction_error_m": error,
                "prior_error_m": float(
                    np.median(
                        np.linalg.norm(transform(surviving, fault) - surviving, axis=1)
                    )
                ),
                "condition": float(condition),
                "geometry_gate": candidate.fits_safety_gate,
                "cycle_gate": candidate.fits_cycle_gate,
                "elapsed_ms": candidate.elapsed_ms,
            }
        )
    return features, labels, rows


def odometry(
    frames: list[tuple[LidarSweep, LidarPose]], *, deskew: bool = True
) -> dict[str, float | int | str]:
    stamps = np.asarray([frame.timestamp_ns for frame, _ in frames], dtype=np.int64)
    if (
        len(frames) < 12
        or np.any(np.diff(stamps) < 75_000_000)
        or np.any(np.diff(stamps) > 150_000_000)
    ):
        raise ValueError("KISS-ICP requires at least twelve contiguous 10 Hz scans")
    config = KISSConfig()
    config.data.max_range = 70
    config.data.deskew = deskew
    config.mapping.voxel_size = 0.55
    engine = KissICP(config)
    reference = [pose.world_from_sensor for _, pose in frames]
    start_frame = np.linalg.inv(reference[0])
    gt = np.array([(start_frame @ pose)[:3, 3] for pose in reference])
    estimates, milliseconds = [], []
    for frame, _ in frames:
        seconds = frame.relative_seconds
        if not 0.05 <= float(np.ptp(seconds)) <= 0.15:
            raise ValueError("unexpected Velodyne return time convention")
        started = time.perf_counter()
        engine.register_frame(frame.xyz_m, (seconds - seconds.min()) / np.ptp(seconds))
        estimates.append(np.asarray(engine.last_pose)[:3, 3].copy())
        milliseconds.append((time.perf_counter() - started) * 1000)
    predictions = np.array(estimates)
    if not np.isfinite(predictions).all():
        raise ValueError("KISS-ICP produced non-finite poses")
    errors = np.linalg.norm(predictions - gt, axis=1)
    return {
        "scans": len(frames),
        "alignment": "initial_frame_only_no_fit",
        "deskew": deskew,
        "traveled_m": float(np.linalg.norm(np.diff(gt, axis=0), axis=1).sum()),
        "kiss_ate_rmse_m": float(np.sqrt(np.mean(errors**2))),
        "kiss_endpoint_error_m": float(errors[-1]),
        "stationary_ate_rmse_m": float(np.sqrt(np.mean(np.sum(gt**2, axis=1)))),
        "constant_velocity_ate_rmse_m": float(
            np.sqrt(
                np.mean(
                    np.sum(
                        (
                            gt
                            - (stamps - stamps[0])[:, None]
                            / (stamps[1] - stamps[0])
                            * gt[1]
                        )
                        ** 2,
                        axis=1,
                    )
                )
            )
        ),
        "kiss_p50_ms": float(np.median(milliseconds)),
        "kiss_p95_ms": float(np.quantile(milliseconds, 0.95)),
    }
