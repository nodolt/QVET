"""Explainable deterministic classifiers for canonical driving events."""

from __future__ import annotations

import statistics
from dataclasses import dataclass
from typing import Literal

from .kinematics import KinematicSample

BehaviorType = Literal["STOP", "ACCELERATE", "DECELERATE", "TURN"]

STOP_SPEED_MPS = 0.2
STOP_DURATION_S = 2.0
ACCELERATION_MPS2 = 1.2
ACCELERATION_DURATION_S = 1.0
DECELERATION_MPS2 = -1.5
DECELERATION_DURATION_S = 1.0
HIGH_SEVERITY_BRAKING_MPS2 = -3.5
TURN_YAW_RATE_RPS = 0.15
TURN_HEADING_CHANGE_RAD = 0.35


@dataclass(frozen=True, slots=True)
class ClassifiedBehavior:
    event_type: BehaviorType
    start_index: int
    end_index: int
    confidence: float
    metrics: dict[str, float]


def classify_behavior(
    samples: tuple[KinematicSample, ...],
) -> tuple[ClassifiedBehavior, ...]:
    """Classify non-overlapping event runs in deterministic priority order."""

    if len(samples) < 2:
        return ()
    if any(
        samples[index].time_ns >= samples[index + 1].time_ns
        for index in range(len(samples) - 1)
    ):
        raise ValueError("kinematic samples must be strictly time ordered")
    claimed: set[int] = set()
    events: list[ClassifiedBehavior] = []
    definitions: tuple[tuple[BehaviorType, tuple[bool, ...]], ...] = (
        ("STOP", tuple(sample.speed_mps < STOP_SPEED_MPS for sample in samples)),
        (
            "TURN",
            tuple(abs(sample.yaw_rate_rps) >= TURN_YAW_RATE_RPS for sample in samples),
        ),
        (
            "DECELERATE",
            tuple(
                sample.longitudinal_accel_mps2 <= DECELERATION_MPS2
                for sample in samples
            ),
        ),
        (
            "ACCELERATE",
            tuple(
                sample.longitudinal_accel_mps2 >= ACCELERATION_MPS2
                for sample in samples
            ),
        ),
    )
    maximum_gap_ns = _maximum_contiguous_gap_ns(samples)
    for event_type, candidates in definitions:
        available = tuple(
            candidate and index not in claimed
            for index, candidate in enumerate(candidates)
        )
        for start, end in _contiguous_runs(samples, available, maximum_gap_ns):
            if not _qualifies(event_type, samples, start, end):
                continue
            event = _build_event(event_type, samples, start, end)
            events.append(event)
            claimed.update(range(start, end + 1))
    return tuple(
        sorted(events, key=lambda event: (samples[event.start_index].time_ns, event.event_type))
    )


def _maximum_contiguous_gap_ns(samples: tuple[KinematicSample, ...]) -> int:
    intervals = tuple(
        samples[index + 1].time_ns - samples[index].time_ns
        for index in range(len(samples) - 1)
    )
    return max(1, round(float(statistics.median(intervals)) * 2.5))


def _contiguous_runs(
    samples: tuple[KinematicSample, ...],
    candidates: tuple[bool, ...],
    maximum_gap_ns: int,
) -> tuple[tuple[int, int], ...]:
    runs: list[tuple[int, int]] = []
    start: int | None = None
    previous: int | None = None
    for index, candidate in enumerate(candidates):
        gap_break = (
            previous is not None
            and samples[index].time_ns - samples[previous].time_ns > maximum_gap_ns
        )
        if candidate and not gap_break:
            if start is None:
                start = index
            previous = index
            continue
        if start is not None and previous is not None:
            runs.append((start, previous))
        start = index if candidate else None
        previous = index if candidate else None
    if start is not None and previous is not None:
        runs.append((start, previous))
    return tuple(runs)


def _qualifies(
    event_type: BehaviorType,
    samples: tuple[KinematicSample, ...],
    start: int,
    end: int,
) -> bool:
    duration_s = _duration_s(samples, start, end)
    if event_type == "STOP":
        return duration_s >= STOP_DURATION_S
    if event_type == "ACCELERATE":
        return duration_s >= ACCELERATION_DURATION_S
    if event_type == "DECELERATE":
        return duration_s >= DECELERATION_DURATION_S
    yaw_change = abs(samples[end].yaw_rad - samples[start].yaw_rad)
    return end > start and yaw_change >= TURN_HEADING_CHANGE_RAD


def _build_event(
    event_type: BehaviorType,
    samples: tuple[KinematicSample, ...],
    start: int,
    end: int,
) -> ClassifiedBehavior:
    window = samples[start : end + 1]
    accelerations = tuple(sample.longitudinal_accel_mps2 for sample in window)
    yaw_change = abs(window[-1].yaw_rad - window[0].yaw_rad)
    duration_s = _duration_s(samples, start, end)
    peak_acceleration = (
        min(accelerations) if event_type == "DECELERATE" else max(accelerations)
    )
    metrics = {
        "peak_accel_mps2": peak_acceleration,
        "speed_delta_mps": window[-1].speed_mps - window[0].speed_mps,
        "yaw_change_rad": yaw_change,
        "duration_s": duration_s,
    }
    if event_type == "DECELERATE":
        metrics["high_severity_braking"] = (
            1.0 if peak_acceleration <= HIGH_SEVERITY_BRAKING_MPS2 else 0.0
        )
    if event_type == "TURN":
        radii = tuple(
            sample.speed_mps / abs(sample.yaw_rate_rps)
            for sample in window
            if abs(sample.yaw_rate_rps) > 0.0
        )
        metrics["turn_radius_m"] = sum(radii) / len(radii)
    confidence = min(sample.confidence for sample in window)
    return ClassifiedBehavior(
        event_type=event_type,
        start_index=start,
        end_index=end,
        confidence=confidence,
        metrics=metrics,
    )


def _duration_s(
    samples: tuple[KinematicSample, ...], start: int, end: int
) -> float:
    return (samples[end].time_ns - samples[start].time_ns) / 1_000_000_000.0
