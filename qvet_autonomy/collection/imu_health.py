"""Bounded host-side IMU quality features and advisory inference fallback."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import groupby, pairwise
from statistics import fmean
from typing import Literal

WINDOW_SAMPLES = 128
ImuVector = tuple[float, float, float, float, float, float]
FEATURES = (
    "max_identical_axis_run_fraction",
    "max_repeated_axis_fraction",
    "max_mean_absolute_axis_step",
    "min_mean_absolute_axis_step",
)


@dataclass(frozen=True, slots=True)
class ImuQuality:
    advice: Literal["HOLD", "MONITOR", "OK"]
    score: float | None
    model: str | None


def features(
    timestamps_ns: Sequence[int], samples: Sequence[ImuVector]
) -> tuple[float, ...]:
    if (
        len(timestamps_ns) != WINDOW_SAMPLES
        or len(samples) != WINDOW_SAMPLES
        or any(type(t) is not int or t <= 0 for t in timestamps_ns)
        or any(not 0 < b - a <= 30_000_000 for a, b in pairwise(timestamps_ns))
        or any(
            len(sample) != 6 or not all(math.isfinite(v) for v in sample)
            for sample in samples
        )
    ):
        raise ValueError("missing or invalid bounded IMU window")
    run, repeated, variation = [], [], []
    for axis in zip(*samples, strict=True):
        run.append(
            max(sum(1 for _ in group) for _, group in groupby(axis)) / WINDOW_SAMPLES
        )
        deltas = [abs(b - a) for a, b in pairwise(axis)]
        repeated.append(fmean(float(d == 0) for d in deltas))
        variation.append(fmean(deltas))
    return max(run), max(repeated), max(variation), min(variation)


def assess(
    timestamps_ns: Sequence[int],
    samples: Sequence[ImuVector],
    *,
    infer: Callable[[tuple[float, ...]], float] | None = None,
    model_id: str | None = None,
) -> ImuQuality:
    try:
        inputs = features(timestamps_ns, samples)
    except (TypeError, ValueError, OverflowError):
        return ImuQuality("HOLD", None, None)
    if inputs[0] >= 0.80:
        return ImuQuality("HOLD", None, None)
    if infer is None and model_id is None:
        return ImuQuality("OK", None, None)
    if infer is None or not model_id:
        return ImuQuality("MONITOR", None, None)
    try:
        score = infer(inputs)
        if not math.isfinite(score) or not 0 <= score <= 1:
            raise ValueError("model score outside probability range")
    except (RuntimeError, ValueError, TypeError):
        return ImuQuality("MONITOR", None, None)
    return ImuQuality("MONITOR" if score >= 0.5 else "OK", score, model_id)
