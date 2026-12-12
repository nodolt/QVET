"""Bounded, advisory comparison of one repeat-survey target in local ENU."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from itertools import combinations
from math import cos, hypot, pi, sin, sqrt
from typing import Annotated, Literal, TypedDict

import numpy as np
from pydantic import Field, model_validator

from qvet_autonomy.world.corridor_change import (
    ChangeContract,
    Digest,
    Identifier,
    Nanoseconds,
)
from qvet_autonomy.world.ray_evidence import F64, RayState, classify

CLOCK_NS = 40_000_000
SCALES = (1.20, 1.20, 0.045, CLOCK_NS / 1e9)
CONTROL_RADIUS = 2.0
TARGET_RADIUS = 3.0
CONTROL_ERROR = 0.055
REFERENCE_ERROR = 0.035
REVISIT_ERROR = 0.020
MIN_RANK_RATIO = 0.023
STABLE_M, CHANGED_M, AGREEMENT_M = 0.30, 0.75, 0.50
XY = tuple[float, float]
XYZ = tuple[float, float, float]
Mode = Literal["timed", "rigid", "nominal"]
Decision = Literal[
    "observed_unchanged", "supported_change", "alignment_suspect", "unresolved"
]


class Pose(ChangeContract):
    time_ns: Nanoseconds
    xy: XY
    yaw: float
    z: float = 0.0


class Calibration(ChangeContract):
    xy: XY
    yaw: float
    valid_from_ns: Nanoseconds
    valid_until_ns: Nanoseconds
    z: float = 1.0


class Reading(ChangeContract):
    time_ns: Nanoseconds
    xyz: XYZ
    modality: Literal["lidar", "radar"]


class LocalVisit(ChangeContract):
    capture_sha256: Digest
    recording_sha256: Digest
    independence_group: Identifier
    calibration: Calibration
    poses: Annotated[tuple[Pose, ...], Field(min_length=2, max_length=2048)]
    readings: Annotated[tuple[Reading, ...], Field(max_length=8192)]


class Controls(ChangeContract):
    fit: Annotated[tuple[XY, ...], Field(min_length=5, max_length=32)]
    validation: Annotated[tuple[XY, ...], Field(min_length=2, max_length=32)]


class Replay(ChangeContract):
    schema_id: Literal["qvet.timed_target_replay/1"] = "qvet.timed_target_replay/1"
    release_id: Identifier
    versions: tuple[int, int]
    artifacts: tuple[Digest, Digest]
    source: Literal["fixture", "research"]
    frame: Identifier
    target_id: Identifier
    anchor: XYZ
    cell: Identifier
    baseline_cutoff_ns: Nanoseconds
    as_of_ns: Nanoseconds
    max_age_ns: Nanoseconds
    controls: Controls
    before: LocalVisit
    after: Annotated[tuple[LocalVisit, ...], Field(min_length=2, max_length=6)]

    @model_validator(mode="after")
    def validate_comparison(self) -> Replay:
        anchors = self.controls.fit + self.controls.validation
        if (
            not 0 < self.baseline_cutoff_ns < self.as_of_ns
            or not self.max_age_ns
            or not 0 < self.versions[0] < self.versions[1] < 2**31
            or self.artifacts[0] == self.artifacts[1]
            or not all(abs(v) <= 250 for xy in (*anchors, self.anchor) for v in xy)
            or any(
                hypot(x - self.anchor[0], y - self.anchor[1])
                <= CONTROL_RADIUS + TARGET_RADIUS + 0.5
                for x, y in anchors
            )
            or any(
                hypot(a[0] - b[0], a[1] - b[1]) <= 2 * CONTROL_RADIUS
                for a, b in combinations(anchors, 2)
            )
        ):
            raise ValueError("invalid comparison or overlapping control/target regions")
        return self


class Provenance(TypedDict):
    capture_sha256: str
    recording_sha256: str
    calibration_sha256: str
    calibration_valid_from_ns: str
    calibration_valid_until_ns: str


class Result(TypedDict):
    decision: Decision
    reasons: list[str]
    next_measurement: str | None
    independent_support: int
    reference_seen_ns: str | None
    revisit_seen_ns: list[str]
    displacement_bounds_m: list[tuple[float, float]]
    validation_rmse_m: list[float]
    rank_ratio: list[float]
    effective_parameters: list[list[float]]
    provenance: list[Provenance]
    nominal_observations: list[Nominal]


class Nominal(TypedDict):
    visit_index: int
    oldest_ns: int
    vector_m: XY
    validation_rmse_m: float


@dataclass(frozen=True)
class Projected:
    ns: int
    ray: tuple[float, float, float, float, float, float, float]
    design: F64
    remainder: float


@dataclass(frozen=True)
class Cluster:
    xy: F64
    design: F64
    remainder: float
    oldest_ns: int


@dataclass(frozen=True)
class Estimate:
    vector: F64
    uncertainty: float


def _rotate(x: float, y: float, angle: float) -> XY:
    return x * cos(angle) - y * sin(angle), x * sin(angle) + y * cos(angle)


def _project(visit: LocalVisit, anchor: XYZ) -> list[Projected]:
    times = np.array([pose.time_ns for pose in visit.poses], dtype=np.int64)
    time0 = int(times[0])
    if not np.all(np.diff(times) > 0):
        raise ValueError("pose times must increase within each visit")
    t = (times - time0) / 1e9
    raw = np.array([(*p.xy, p.yaw, p.z) for p in visit.poses], dtype=np.float64)
    cal = visit.calibration
    if not np.isfinite(raw).all() or not all(
        abs(v) <= 5 for v in (*cal.xy, cal.z, cal.yaw)
    ):
        raise ValueError("invalid pose or mount geometry")
    raw[:, 2] = np.unwrap(raw[:, 2])
    output: list[Projected] = []
    for reading in visit.readings:
        if not all(abs(value) <= 125 for value in reading.xyz):
            raise ValueError("return exceeds the local metric bound")
        ns = reading.time_ns
        lo, hi = ns - CLOCK_NS, ns + CLOCK_NS
        if (
            not cal.valid_from_ns <= lo < hi < cal.valid_until_ns
            or not times[0] <= lo < hi <= times[-1]
        ):
            continue
        i, j = (
            int(np.searchsorted(times, lo, side="right")) - 1,
            int(np.searchsorted(times, hi)),
        )
        if np.max(np.diff(times[i : j + 1])) > 250_000_000:
            continue
        delta = SCALES[3]
        center = (ns - time0) / 1e9
        inside = t[(t > center - delta) & (t < center + delta)]
        query = np.r_[center - delta, center + delta, center, inside]
        values = np.column_stack(
            [np.interp(query, t, raw[:, index]) for index in range(4)]
        )
        x, y, yaw, z = map(float, values[2])
        vx, vy, omega = map(float, (values[1, :3] - values[0, :3]) / (2 * delta))
        sx, sy = _rotate(*cal.xy, yaw)
        dx, dy = _rotate(*reading.xyz[:2], yaw + cal.yaw)
        px, py = x + sx + dx, y + sy + dy
        relative = (px - anchor[0], py - anchor[1])
        clock_x, clock_y = vx - omega * (sy + dy), vy + omega * (sx + dx)
        design = np.array(
            ((1.0, 0.0, -relative[1], clock_x), (0.0, 1.0, relative[0], clock_y))
        )
        # Piecewise-linear translation/angle extrema occur at knots or the endpoints.
        offset = query - center
        xy_error = values[:, :2] - values[2, :2] - offset[:, None] * np.array((vx, vy))
        yaw_error = values[:, 2] - yaw - offset * omega
        yaw_max = float(np.max(np.abs(values[:, 2] - yaw)))
        clock_error = float(np.max(np.linalg.norm(xy_error, axis=1))) + hypot(
            sx + dx, sy + dy
        ) * (float(np.max(np.abs(yaw_error))) + yaw_max**2 / 2)
        # Bound small-angle yaw and its composition with the clock-induced translation.
        yaw_bound = SCALES[2]
        remainder = (
            clock_error
            + yaw_bound * (delta * hypot(clock_x, clock_y) + clock_error)
            + yaw_bound**2 * hypot(*relative) / 2
        )
        output.append(
            Projected(
                ns,
                (
                    x + sx,
                    y + sy,
                    z + cal.z,
                    px,
                    py,
                    z + cal.z + reading.xyz[2],
                    1.0 if reading.modality == "lidar" else 2.0,
                ),
                design,
                remainder,
            )
        )
    return output


def _cluster(
    rows: list[Projected], xy: XY, radius: float, *, height: float | None = None
) -> tuple[Cluster | None, str]:
    nearby = [p for p in rows if hypot(p.ray[3] - xy[0], p.ray[4] - xy[1]) <= radius]
    lidar = [
        p
        for p in nearby
        if p.ray[-1] == 1 and (height is None or abs(p.ray[5] - height) <= 0.35)
    ]
    if len(lidar) < 2:
        if height is not None and rows:
            x, y = xy
            footprint = np.array(
                [
                    [
                        x - 0.22,
                        y - 0.22,
                        height - 0.22,
                        x + 0.22,
                        y + 0.22,
                        height + 0.22,
                        0.03,
                    ]
                ]
            )
            states = classify(np.array([p.ray for p in rows]), footprint)
            if int(np.count_nonzero(states == RayState.LIDAR_OCCLUDED)) >= 2:
                return None, "occluded_target"
        return None, "radar_without_lidar" if any(
            p.ray[-1] == 2 for p in nearby
        ) else "missing_target_geometry"
    points = np.array([p.ray[3:5] for p in lidar])
    if float(np.linalg.norm(np.ptp(points, axis=0))) > 0.27:
        return None, "ambiguous_target_candidates"
    return Cluster(
        points.mean(axis=0),
        np.mean([p.design for p in lidar], axis=0),
        max(p.remainder for p in lidar),
        min(p.ns for p in lidar),
    ), "positive_geometry"


def _controls(
    reference: list[Projected],
    current: list[Projected],
    anchors: tuple[XY, ...],
    n: int,
) -> tuple[F64, F64, F64]:
    pairs = [
        (
            _cluster(reference, a, CONTROL_RADIUS)[0],
            _cluster(current, a, CONTROL_RADIUS)[0],
        )
        for a in anchors
    ]
    available = [(a, b) for a, b in pairs if a is not None and b is not None]
    if not available:
        return np.empty((0, n)), np.empty((0,)), np.empty((0,))
    return (
        np.concatenate([b.design[:, :n] * np.array(SCALES[:n]) for a, b in available]),
        np.concatenate([a.xy - b.xy for a, b in available]),
        np.array([CONTROL_ERROR + b.remainder for a, b in available]),
    )


def _fit(a: F64, b: F64, budgets: F64) -> tuple[F64, F64, F64, float, float] | None:
    # Fit one point per control region. A single bad patch must not dominate.
    weights = np.ones(len(budgets))
    for _ in range(6):
        w = np.repeat(np.sqrt(weights), 2)
        solution = np.linalg.lstsq(a * w[:, None], b * w, rcond=None)[0]
        errors = np.linalg.norm((a @ solution - b).reshape(-1, 2), axis=1)
        weights = np.minimum(1.0, budgets / np.maximum(errors, 1e-12))
    keep = errors <= 2 * budgets
    if int(keep.sum()) < max(5, len(budgets) - len(budgets) // 5):
        return None
    selected = np.repeat(keep, 2)
    matrix, targets = a[selected], b[selected]
    singular = np.linalg.svd(matrix, compute_uv=False)
    ratio = float(singular[-1] / singular[0]) if singular[0] else 0.0
    solution = np.linalg.lstsq(matrix, targets, rcond=None)[0]
    # Every admissible parameter lies in this outer ellipsoid: inv maps
    # the residual budget ball back into parameter space. No point estimate vote.
    allowance = float(np.linalg.norm(budgets[keep]))
    residual = float(np.linalg.norm(matrix @ solution - targets))
    if residual > allowance:
        return None
    residuals = np.linalg.norm((matrix @ solution - targets).reshape(-1, 2), axis=1)
    return (
        solution,
        matrix,
        budgets[keep] + residuals,
        sqrt(max(0.0, allowance**2 - residual**2)),
        ratio,
    )


def _directional_radius(design: F64, controls: F64, budgets: F64) -> float:
    """Outer radius from control disks; a dual certificate in each sampled direction."""
    directions = 16
    normalized = controls / np.repeat(budgets, 2)[:, None]
    upper = 0.0
    for angle in np.arange(directions) * (2 * pi / directions):
        target = np.array((cos(angle), sin(angle))) @ design
        weights = np.ones(len(normalized))
        for _ in range(5):
            weighted = normalized * np.sqrt(weights)[:, None]
            coeff = np.linalg.lstsq(weighted.T, target, rcond=None)[0] * np.sqrt(
                weights
            )
            weights = np.repeat(
                np.maximum(np.linalg.norm(coeff.reshape(-1, 2), axis=1), 1e-5), 2
            )
        residual = target - normalized.T @ coeff
        # Center and feasible parameters each lie in [-1,1]. Bound numerical
        # decomposition error too; solver convergence is not a safety assumption.
        support = float(
            np.linalg.norm(coeff.reshape(-1, 2), axis=1).sum()
            + 2 * np.abs(residual).sum()
        )
        upper = max(upper, support)
    return upper / cos(pi / directions)


def _geometry_digest(visit: LocalVisit) -> str:
    stable = sorted(
        (item.modality, *(v or 0.0 for v in item.xyz)) for item in visit.readings
    )
    return hashlib.sha256(
        json.dumps(stable, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def compare_target(replay: Replay, mode: Mode = "timed") -> Result:
    reasons: list[str] = []
    rmses: list[float] = []
    ratios: list[float] = []
    observations: list[Estimate] = []
    revisit_times: list[str] = []
    nominal: list[Nominal] = []
    parameters: list[list[float]] = []
    provenance: list[Provenance] = [
        {
            "capture_sha256": visit.capture_sha256,
            "recording_sha256": visit.recording_sha256,
            "calibration_sha256": hashlib.sha256(
                visit.calibration.model_dump_json().encode()
            ).hexdigest(),
            "calibration_valid_from_ns": str(visit.calibration.valid_from_ns),
            "calibration_valid_until_ns": str(visit.calibration.valid_until_ns),
        }
        for visit in (replay.before, *replay.after)
    ]
    baseline = [
        p
        for p in _project(replay.before, replay.anchor)
        if CLOCK_NS <= replay.baseline_cutoff_ns - p.ns <= replay.max_age_ns - CLOCK_NS
    ]
    target, _ = _cluster(baseline, replay.anchor[:2], 0.33, height=replay.anchor[2])
    seen: list[tuple[str, str, str, str]] = []
    n = 4 if mode == "timed" else 3
    for index, visit in enumerate(replay.after, 1):
        identity = (
            visit.capture_sha256,
            visit.recording_sha256,
            visit.independence_group,
            _geometry_digest(visit),
        )
        origin = (
            replay.before.capture_sha256,
            replay.before.recording_sha256,
            replay.before.independence_group,
            _geometry_digest(replay.before),
        )
        if any(
            any(x == y for x, y in zip(identity, prior, strict=True))
            for prior in [origin, *seen]
        ):
            reasons.append("correlated_capture_or_look")
            continue
        seen.append(identity)
        if target is None:
            reasons.append("missing_reference_target")
            continue
        current = [
            p
            for p in _project(visit, replay.anchor)
            if replay.baseline_cutoff_ns < p.ns - CLOCK_NS
            and p.ns + CLOCK_NS <= replay.as_of_ns
        ]
        fresh = [
            p for p in current if replay.as_of_ns - p.ns <= replay.max_age_ns - CLOCK_NS
        ]
        patch, kind = _cluster(
            fresh, replay.anchor[:2], TARGET_RADIUS, height=replay.anchor[2]
        )
        if patch is None:
            old, _ = _cluster(
                current, replay.anchor[:2], TARGET_RADIUS, height=replay.anchor[2]
            )
            reasons.append("stale_target_observations" if old is not None else kind)
            continue
        raw_vector = patch.xy - target.xy
        a, b, budgets = _controls(baseline, fresh, replay.controls.fit, n)
        val, truth, tolerance = _controls(
            baseline, fresh, replay.controls.validation, n
        )
        if len(budgets) < 5 or len(tolerance) < 2:
            reasons.append("missing_disjoint_control_geometry")
            continue
        if mode == "nominal":
            rmse = float(np.linalg.norm(truth) / sqrt(len(tolerance)))
            rmses.append(rmse)
            nominal.append(
                {
                    "visit_index": index,
                    "oldest_ns": patch.oldest_ns,
                    "vector_m": (float(raw_vector[0]), float(raw_vector[1])),
                    "validation_rmse_m": rmse,
                }
            )
            observations.append(Estimate(raw_vector, CONTROL_ERROR))
            revisit_times.append(str(patch.oldest_ns))
            continue
        solution = _fit(a, b, budgets)
        if solution is None:
            reasons.append("alignment_fit_failed")
            continue
        center, fit_rows, fit_limits, radius, rank = solution
        ratios.append(rank)
        if rank < MIN_RANK_RATIO:
            reasons.append(
                "timing_translation_confounded"
                if n == 4
                else "alignment_rank_deficient"
            )
            continue
        if np.any(np.abs(center) > 1.0):
            reasons.append("alignment_outside_assumptions")
            continue
        errors = np.linalg.norm((val @ center - truth).reshape(-1, 2), axis=1)
        rmses.append(float(np.linalg.norm(errors) / sqrt(len(tolerance))))
        if np.any(errors > tolerance):
            reasons.append("withheld_controls_disagree")
            continue
        parameters.append((center * np.array(SCALES[:n])).tolist())
        design = patch.design[:, :n] * np.array(SCALES[:n])
        fit_only = (
            float(np.linalg.norm(design @ np.linalg.pinv(fit_rows), ord=2)) * radius
        )
        # The second set constrains the envelope, never the fitted center or associations.
        combined = np.concatenate((fit_rows, val))
        checked = float(
            np.linalg.norm(design @ np.linalg.pinv(combined), ord=2)
        ) * hypot(radius, float(np.linalg.norm(tolerance + errors)))
        directional = _directional_radius(
            design, combined, np.concatenate((fit_limits, tolerance + errors))
        )
        uncertainty = (
            min(fit_only, checked, directional)
            + patch.remainder
            + REFERENCE_ERROR
            + REVISIT_ERROR
        )
        corrected = raw_vector + design @ center
        if float(np.linalg.norm(corrected)) + uncertainty >= TARGET_RADIUS:
            reasons.append("association_crosses_target_gate")
            continue
        # Reject outsiders that could enter the fixed target search gate under
        # the same feasible alignment; do not reassociate on a favorable draw.
        inverse = np.linalg.pinv(combined)
        remaining = hypot(radius, float(np.linalg.norm(tolerance + errors)))
        already_seen = (
            p
            for p in fresh
            if p.ray[-1] == 1 and abs(p.ray[5] - replay.anchor[2]) <= 0.35
        )
        outsider = False
        for point in already_seen:
            nominal_xy = np.array(point.ray[3:5]) - replay.anchor[:2]
            if np.linalg.norm(nominal_xy) <= TARGET_RADIUS:
                continue
            motion = point.design[:, :n] * np.array(SCALES[:n])
            bound = (
                float(np.linalg.norm(motion @ inverse, ord=2)) * remaining
                + point.remainder
                + REVISIT_ERROR
            )
            if np.linalg.norm(nominal_xy + motion @ center) - bound <= TARGET_RADIUS:
                outsider = True
                break
        if outsider:
            reasons.append("alternate_return_can_enter_target_gate")
            continue
        observations.append(Estimate(corrected, uncertainty))
        revisit_times.append(str(patch.oldest_ns))

    limits = [
        (
            max(0.0, float(np.linalg.norm(o.vector)) - o.uncertainty),
            float(np.linalg.norm(o.vector)) + o.uncertainty,
        )
        for o in observations
    ]
    decision: Decision = "unresolved"
    reason = None
    if len(observations) >= 2 and not reasons:
        if all(high <= STABLE_M for _, high in limits):
            decision = "observed_unchanged"
        elif all(low >= CHANGED_M for low, _ in limits) and all(
            # Both vectors subtract the same reference target. Its common error
            # cancels in a revisit-to-revisit consistency check, not in the margins.
            np.linalg.norm(a.vector - b.vector)
            + a.uncertainty
            + b.uncertainty
            - 2 * REFERENCE_ERROR
            <= AGREEMENT_M
            for a, b in combinations(observations, 2)
        ):
            decision = "supported_change"
        else:
            reasons.append("displacement_bounds_or_visits_disagree")
    if decision == "unresolved":
        if any(
            r.startswith("alignment_")
            or r in ("timing_translation_confounded", "withheld_controls_disagree")
            for r in reasons
        ):
            decision = "alignment_suspect"
            reason = "Collect synchronized controls with turns and speed variation; independently check mount calibration."
        elif "correlated_capture_or_look" in reasons:
            reason = (
                "Collect a new look from a separately operated recording and mount."
            )
        else:
            reason = "Collect a fresh opposite-side LiDAR view that separates the pinned target from nearby objects."
    return {
        "decision": decision,
        "reasons": sorted(set(reasons)),
        "next_measurement": reason,
        "independent_support": len(observations),
        "displacement_bounds_m": limits,
        "reference_seen_ns": str(target.oldest_ns) if target else None,
        "revisit_seen_ns": revisit_times,
        "validation_rmse_m": rmses,
        "rank_ratio": ratios,
        "effective_parameters": parameters,
        "provenance": provenance,
        "nominal_observations": nominal,
    }
