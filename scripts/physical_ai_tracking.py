"""Class-agnostic LiDAR proposals and Stone Soup tracking on equal detections."""

from __future__ import annotations

import math
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import numpy as np
from scipy.optimize import linear_sum_assignment
from sklearn.cluster import DBSCAN
from stonesoup.dataassociator.neighbour import GNNWith2DAssignment
from stonesoup.hypothesiser.distance import DistanceHypothesiser
from stonesoup.measures import Mahalanobis
from stonesoup.models.measurement.linear import LinearGaussian
from stonesoup.models.transition.linear import (
    CombinedLinearGaussianTransitionModel,
    ConstantVelocity,
)
from stonesoup.predictor.kalman import KalmanPredictor
from stonesoup.types.detection import Detection
from stonesoup.types.state import GaussianState, State
from stonesoup.types.track import Track
from stonesoup.updater.kalman import KalmanUpdater

from qvet_autonomy.ingest.boreas_lidar import LidarPose, LidarSweep, Points
from scripts.physical_ai_spatial import thin

XY = tuple[float, float]
PROPOSAL_FEATURES = (
    "voxel_returns",
    "length_p90_m",
    "width_p90_m",
    "height_p90_m",
    "height_median_sensor_m",
    "range_sensor_m",
    "major_axis_sigma_m",
    "minor_axis_sigma_m",
    "voxel_return_density_m3",
)
ASSOCIATION_GATE = 3.03485


class ProposalDistance(Mahalanobis):
    """Discount only in-gate associations; never alter the geometric gate."""

    def __call__(self, state1: State, state2: State) -> float:
        distance = float(super().__call__(state1, state2))
        if distance < ASSOCIATION_GATE and isinstance(state2, Detection):
            quality = float(state2.metadata["proposal_quality"])
            return distance * (1.0 - 0.25 * quality)
        return distance


@dataclass(frozen=True, slots=True)
class Proposal:
    xy: XY
    features: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Frame:
    timestamp_ns: int
    proposals: tuple[Proposal, ...]
    truth: tuple[tuple[str, XY], ...]


@dataclass(frozen=True, slots=True)
class TrackPoint:
    track_id: int
    time_ns: int
    xy: XY
    sigma_xy_m: XY | None
    detection_index: int
    velocity_xy_mps: XY | None = None


def read_frame(
    sweep: LidarSweep, pose: LidarPose, labels: bytes, origin: Points
) -> Frame:
    points = sweep.xyz_m
    range_m = np.linalg.norm(points[:, :2], axis=1)
    crop = thin(
        points[
            (range_m >= 3)
            & (range_m <= 37)
            & (points[:, 2] >= -1.35)
            & (points[:, 2] <= 2.5)
        ],
        0.22,
        18000,
    )
    proposals = []
    if len(crop) >= 6:
        membership = DBSCAN(eps=0.72, min_samples=6, n_jobs=1).fit_predict(crop[:, :2])
        for group in sorted(set(membership) - {-1}):
            cluster = crop[membership == group]
            center = np.median(cluster, axis=0)
            singular = np.linalg.svd(
                cluster[:, :2] - center[:2], compute_uv=False
            ) / np.sqrt(len(cluster))
            extents = np.quantile(cluster, 0.95, axis=0) - np.quantile(
                cluster, 0.05, axis=0
            )
            if len(cluster) < 8 or max(extents[:2]) > 12 or min(extents[:2]) < 0.10:
                continue
            projected = pose.project(center[None, :])[0] - origin
            proposals.append(
                Proposal(
                    (float(projected[0]), float(projected[1])),
                    (
                        float(len(cluster)),
                        float(max(extents[:2])),
                        float(min(extents[:2])),
                        float(extents[2]),
                        float(center[2]),
                        float(np.linalg.norm(center[:2])),
                        float(singular[0]),
                        float(singular[1]),
                        float(len(cluster) / np.prod(np.maximum(extents, 0.22))),
                    ),
                )
            )
    truth = []
    for line in labels.decode().splitlines():
        fields = line.split()
        if len(fields) != 10:
            raise ValueError("unexpected Boreas Objects tracking label format")
        label, kind = fields[:2]
        point = np.array([float(x) for x in fields[5:8]])
        if not np.isfinite(point).all():
            raise ValueError("invalid annotated target position")
        if (
            kind.lower() not in ("car", "pedestrian", "cyclist")
            or not 3 <= np.linalg.norm(point[:2]) <= 35
            or int(fields[9]) < 10
        ):
            continue
        projected = pose.project(point[None, :])[0] - origin
        truth.append((label, (float(projected[0]), float(projected[1]))))
    return Frame(sweep.timestamp_ns, tuple(proposals), tuple(truth))


def spatial_matches(
    a: list[XY], b: list[XY], limit: float = 2.25
) -> list[tuple[int, int, float]]:
    if not a or not b:
        return []
    dist = np.linalg.norm(np.array(a)[:, None, :] - np.array(b)[None, :, :], axis=2)
    rows, cols = linear_sum_assignment(np.where(dist <= limit, dist, 1.0e5))
    return [
        (int(i), int(j), float(dist[i, j]))
        for i, j in zip(rows, cols, strict=True)
        if dist[i, j] <= limit
    ]


def proposal_labels(frame: Frame) -> list[int]:
    positive = {
        i
        for i, _, _ in spatial_matches(
            [p.xy for p in frame.proposals], [xy for _, xy in frame.truth]
        )
    }
    return [int(i in positive) for i in range(len(frame.proposals))]


def track_sequence(
    frames: list[tuple[int, tuple[XY, ...]]],
    *,
    global_assignment: bool,
    proposal_scores: Sequence[Sequence[float]] | None = None,
) -> tuple[list[list[TrackPoint]], list[float]]:
    if proposal_scores is not None and (
        not global_assignment
        or len(proposal_scores) != len(frames)
        or any(
            len(scores) != len(points) or any(not 0 <= q <= 1 for q in scores)
            for scores, (_, points) in zip(proposal_scores, frames, strict=True)
        )
    ):
        raise ValueError("bounded scores must correspond to every proposal")
    transition = CombinedLinearGaussianTransitionModel(
        [ConstantVelocity(1.4), ConstantVelocity(1.4)]
    )
    measurement = LinearGaussian(4, [0, 2], np.eye(2) * 0.40**2)
    predictor, updater = KalmanPredictor(transition), KalmanUpdater(measurement)
    hypothesiser = DistanceHypothesiser(
        predictor,
        updater,
        ProposalDistance() if proposal_scores is not None else Mahalanobis(),
        missed_distance=ASSOCIATION_GATE,
    )
    associator = GNNWith2DAssignment(hypothesiser)
    active: dict[int, tuple[Track, int, int]] = {}
    next_id = 1
    origin_ns = frames[0][0]
    output: list[list[TrackPoint]] = []
    times = []
    for frame_index, (ns, points) in enumerate(frames):
        if frame_index and ns <= frames[frame_index - 1][0]:
            raise ValueError("tracker requires increasing frame timestamps")
        started = time.perf_counter()
        timestamp = datetime(2000, 1, 1, tzinfo=UTC) + timedelta(
            microseconds=(ns - origin_ns) // 1000
        )
        active = {
            key: item for key, item in active.items() if ns - item[2] <= 750_000_000
        }
        detections = [
            Detection(
                point,
                timestamp=timestamp,
                measurement_model=measurement,
                metadata={
                    "source_index": i,
                    "proposal_quality": proposal_scores[frame_index][i]
                    if proposal_scores is not None
                    else 0.0,
                },
            )
            for i, point in enumerate(points)
        ]
        matched = {}
        if global_assignment and active and detections:
            hypotheses = associator.associate(
                [v[0] for v in active.values()], detections, timestamp
            )
            for key, (track, _, _) in active.items():
                hypothesis = hypotheses[track]
                if hypothesis:
                    matched[key] = (
                        hypothesis.measurement.metadata["source_index"],
                        updater.update(hypothesis),
                    )
        elif not global_assignment:
            edges: list[tuple[float, int, int]] = []
            for key, (track, _, last) in active.items():
                position = (
                    float(track.state_vector[0, 0]),
                    float(track.state_vector[2, 0]),
                )
                gate = 1.15 + 5.0 * (ns - last) / 1e9
                edges.extend(
                    (math.dist(point, position), key, i)
                    for i, point in enumerate(points)
                    if math.dist(point, position) <= gate
                )
            used: set[int] = set()
            for _, key, i in sorted(edges):
                if key not in matched and i not in used:
                    used.add(i)
                    matched[key] = (
                        i,
                        GaussianState(
                            [points[i][0], 0, points[i][1], 0], np.eye(4), timestamp
                        ),
                    )
        result = []
        for key, (i, state) in matched.items():
            track, hits, _ = active[key]
            track.append(state)
            active[key] = (track, hits + 1, ns)
            if hits >= 1:
                x, y = float(state.state_vector[0, 0]), float(state.state_vector[2, 0])
                sigma = (
                    (
                        math.sqrt(float(state.covar[0, 0])),
                        math.sqrt(float(state.covar[2, 2])),
                    )
                    if global_assignment
                    else None
                )
                velocity = (
                    (float(state.state_vector[1, 0]), float(state.state_vector[3, 0]))
                    if global_assignment
                    else None
                )
                result.append(TrackPoint(key, ns, (x, y), sigma, i, velocity))
        used_indexes = {i for i, _ in matched.values()}
        for i, (x, y) in enumerate(points):
            if i not in used_indexes:
                active[next_id] = (
                    Track(
                        [
                            GaussianState(
                                [x, 0, y, 0], np.diag([0.16, 9, 0.16, 9]), timestamp
                            )
                        ]
                    ),
                    1,
                    ns,
                )
                next_id += 1
        output.append(result)
        times.append((time.perf_counter() - started) * 1000)
    return output, times


def tracking_scores(
    output: list[list[TrackPoint]], truth: list[tuple[tuple[str, XY], ...]]
) -> dict[str, int | float | None]:
    prior: dict[str, int] = {}
    last_seen: dict[str, int] = {}
    pairs: Counter[tuple[str, int]] = Counter()
    errors, missed, false_positive, switches, fragments = [], 0, 0, 0, 0
    total_truth, total_tracks = 0, 0
    for index, (tracks, expected) in enumerate(zip(output, truth, strict=True)):
        matches = spatial_matches(
            [item.xy for item in tracks], [xy for _, xy in expected]
        )
        total_truth += len(expected)
        total_tracks += len(tracks)
        missed += len(expected) - len(matches)
        false_positive += len(tracks) - len(matches)
        for i, j, distance in matches:
            key, track_id = expected[j][0], tracks[i].track_id
            switches += int(key in prior and prior[key] != track_id)
            fragments += int(key in last_seen and index - last_seen[key] > 1)
            prior[key], last_seen[key] = track_id, index
            pairs[key, track_id] += 1
            errors.append(distance)
    identity_count = 0
    if pairs:
        ids = sorted({truth_id for truth_id, _ in pairs})
        track_ids = sorted({track for _, track in pairs})
        weights = np.array([[pairs[i, j] for j in track_ids] for i in ids])
        match_a, match_b = linear_sum_assignment(weights, maximize=True)
        identity_count = int(weights[match_a, match_b].sum())
    return {
        "truth": total_truth,
        "predictions": total_tracks,
        "misses": missed,
        "false_positives": false_positive,
        "id_switches": switches,
        "fragmentations": fragments,
        "identity_true_positives": identity_count,
        "match_conditioned_identity_f1_at_2_25m": 2
        * identity_count
        / max(1, total_truth + total_tracks),
        "median_localization_m": float(np.median(errors)) if errors else None,
    }
