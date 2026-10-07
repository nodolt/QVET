"""Deterministic temporal freshness scoring for WorldGraph spatial units."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

DEFAULT_HALF_LIFE_SECONDS = 604_800.0
NANOSECONDS_PER_SECOND = 1_000_000_000


@dataclass(frozen=True, slots=True, kw_only=True)
class FreshnessObservation:
    last_observed_ns: int
    category: str | None = None
    weight: float = 1.0

    def __post_init__(self) -> None:
        if self.last_observed_ns < 0:
            raise ValueError("last_observed_ns must be non-negative")
        if not math.isfinite(self.weight) or self.weight <= 0.0:
            raise ValueError("freshness observation weight must be positive and finite")


@dataclass(frozen=True, slots=True, kw_only=True)
class SpatialFreshnessScore:
    spatial_id: str
    spatial_kind: Literal["TILE", "H3_CELL"]
    score: float
    gain: float
    observation_count: int
    latest_observed_ns: int
    evaluated_at_ns: int


def freshness_score(
    current_time_ns: int,
    last_observed_ns: int,
    *,
    half_life_seconds: float = DEFAULT_HALF_LIFE_SECONDS,
) -> float:
    """Return exponential freshness in the inclusive range [0.0, 1.0]."""

    _validate_times(current_time_ns, last_observed_ns)
    _validate_half_life(half_life_seconds)
    age_seconds = (current_time_ns - last_observed_ns) / NANOSECONDS_PER_SECOND
    decay_constant = math.log(2.0) / half_life_seconds
    return math.exp(-decay_constant * age_seconds)


def freshness_gain(
    current_time_ns: int,
    last_observed_ns: int,
    *,
    half_life_seconds: float = DEFAULT_HALF_LIFE_SECONDS,
) -> float:
    """Return the non-negative gain obtained by refreshing an observation now."""

    score = freshness_score(
        current_time_ns,
        last_observed_ns,
        half_life_seconds=half_life_seconds,
    )
    return max(0.0, 1.0 - score)


def aggregate_tile_freshness(
    tile_id: str,
    observations: tuple[FreshnessObservation, ...],
    *,
    current_time_ns: int,
    default_half_life_seconds: float = DEFAULT_HALF_LIFE_SECONDS,
    half_life_seconds_by_category: Mapping[str, float] | None = None,
) -> SpatialFreshnessScore:
    return _aggregate_freshness(
        tile_id,
        "TILE",
        observations,
        current_time_ns=current_time_ns,
        default_half_life_seconds=default_half_life_seconds,
        half_life_seconds_by_category=half_life_seconds_by_category,
    )


def aggregate_h3_freshness(
    h3_cell: str,
    observations: tuple[FreshnessObservation, ...],
    *,
    current_time_ns: int,
    default_half_life_seconds: float = DEFAULT_HALF_LIFE_SECONDS,
    half_life_seconds_by_category: Mapping[str, float] | None = None,
) -> SpatialFreshnessScore:
    return _aggregate_freshness(
        h3_cell,
        "H3_CELL",
        observations,
        current_time_ns=current_time_ns,
        default_half_life_seconds=default_half_life_seconds,
        half_life_seconds_by_category=half_life_seconds_by_category,
    )


def _aggregate_freshness(
    spatial_id: str,
    spatial_kind: Literal["TILE", "H3_CELL"],
    observations: tuple[FreshnessObservation, ...],
    *,
    current_time_ns: int,
    default_half_life_seconds: float,
    half_life_seconds_by_category: Mapping[str, float] | None,
) -> SpatialFreshnessScore:
    if not spatial_id.strip():
        raise ValueError("spatial_id must not be empty")
    if not observations:
        raise ValueError("freshness aggregation requires observations")
    _validate_half_life(default_half_life_seconds)
    overrides = half_life_seconds_by_category or {}
    for value in overrides.values():
        _validate_half_life(value)
    weighted_score = 0.0
    total_weight = 0.0
    for observation in observations:
        half_life = default_half_life_seconds
        if observation.category is not None:
            half_life = overrides.get(observation.category, half_life)
        weighted_score += observation.weight * freshness_score(
            current_time_ns,
            observation.last_observed_ns,
            half_life_seconds=half_life,
        )
        total_weight += observation.weight
    score = weighted_score / total_weight
    return SpatialFreshnessScore(
        spatial_id=spatial_id,
        spatial_kind=spatial_kind,
        score=score,
        gain=max(0.0, 1.0 - score),
        observation_count=len(observations),
        latest_observed_ns=max(
            observation.last_observed_ns for observation in observations
        ),
        evaluated_at_ns=current_time_ns,
    )


def _validate_times(current_time_ns: int, last_observed_ns: int) -> None:
    if last_observed_ns < 0:
        raise ValueError("last_observed_ns must be non-negative")
    if current_time_ns < last_observed_ns:
        raise ValueError("current_time_ns must not precede last_observed_ns")


def _validate_half_life(half_life_seconds: float) -> None:
    if not math.isfinite(half_life_seconds) or half_life_seconds <= 0.0:
        raise ValueError("half_life_seconds must be positive and finite")
