"""Coordinated max-pressure control with downstream storage protection."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class LaneState:
    lane_id: str
    queue: float
    capacity: float
    priority_weight: float = 1.0

    def __post_init__(self) -> None:
        if not self.lane_id:
            raise ValueError("lane_id must not be empty")
        if not isfinite(self.queue) or self.queue < 0.0:
            raise ValueError("queue must be finite and non-negative")
        if not isfinite(self.capacity) or self.capacity <= 0.0:
            raise ValueError("capacity must be finite and positive")
        if not isfinite(self.priority_weight) or self.priority_weight <= 0.0:
            raise ValueError("priority_weight must be finite and positive")

    @property
    def occupancy(self) -> float:
        return min(self.queue / self.capacity, 1.0)


@dataclass(frozen=True, slots=True)
class Movement:
    incoming_lane: str
    outgoing_lane: str
    turning_ratio: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.turning_ratio <= 1.0:
            raise ValueError("turning_ratio must be within [0, 1]")


@dataclass(frozen=True, slots=True)
class PhasePlan:
    phase_index: int
    movements: tuple[Movement, ...]

    def __post_init__(self) -> None:
        if self.phase_index < 0:
            raise ValueError("phase_index must be non-negative")
        if not self.movements:
            raise ValueError("a phase must serve at least one movement")


@dataclass(frozen=True, slots=True)
class PhasePressureScore:
    phase_index: int
    raw_pressure: float
    spillback_penalty: float
    adjusted_pressure: float
    blocked_receivers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PressureDecision:
    selected_phase: int
    scores: tuple[PhasePressureScore, ...]
    reason: str


class CoordinatedMaxPressureController:
    """Select the safe phase with the highest capacity-aware pressure."""

    def __init__(
        self,
        *,
        spillback_threshold: float = 0.85,
        spillback_penalty: float = 100.0,
    ) -> None:
        if not 0.0 < spillback_threshold < 1.0:
            raise ValueError("spillback_threshold must be within (0, 1)")
        if spillback_penalty < 0.0:
            raise ValueError("spillback_penalty must be non-negative")
        self._spillback_threshold = spillback_threshold
        self._spillback_penalty = spillback_penalty

    def score_phase(
        self,
        phase: PhasePlan,
        lanes: Mapping[str, LaneState],
    ) -> PhasePressureScore:
        raw_pressure = 0.0
        storage_penalty = 0.0
        blocked_receivers: list[str] = []
        denominator = 1.0 - self._spillback_threshold

        for movement in phase.movements:
            incoming = lanes.get(movement.incoming_lane)
            outgoing = lanes.get(movement.outgoing_lane)
            if incoming is None or outgoing is None:
                missing = (
                    movement.incoming_lane
                    if incoming is None
                    else movement.outgoing_lane
                )
                raise KeyError(f"missing lane state: {missing}")

            raw_pressure += (
                incoming.priority_weight * incoming.queue
                - outgoing.priority_weight * outgoing.queue * movement.turning_ratio
            )
            if outgoing.occupancy > self._spillback_threshold:
                saturation = (
                    outgoing.occupancy - self._spillback_threshold
                ) / denominator
                storage_penalty += (
                    self._spillback_penalty * saturation * movement.turning_ratio
                )
                blocked_receivers.append(outgoing.lane_id)

        return PhasePressureScore(
            phase_index=phase.phase_index,
            raw_pressure=raw_pressure,
            spillback_penalty=storage_penalty,
            adjusted_pressure=raw_pressure - storage_penalty,
            blocked_receivers=tuple(sorted(set(blocked_receivers))),
        )

    def select_phase(
        self,
        *,
        phases: tuple[PhasePlan, ...],
        lanes: Mapping[str, LaneState],
        current_phase: int,
        allowed_transitions: Mapping[int, set[int] | frozenset[int]],
        coordination_bias: Mapping[int, float] | None = None,
    ) -> PressureDecision:
        if not phases:
            raise ValueError("at least one phase is required")
        allowed = allowed_transitions.get(current_phase, frozenset({current_phase}))
        scores = tuple(self.score_phase(phase, lanes) for phase in phases)
        bias = coordination_bias or {}
        eligible = [score for score in scores if score.phase_index in allowed]
        if not eligible:
            raise ValueError(f"no safe transition from phase {current_phase}")

        selected = max(
            eligible,
            key=lambda score: (
                score.adjusted_pressure + bias.get(score.phase_index, 0.0),
                score.phase_index == current_phase,
                -score.phase_index,
            ),
        )
        return PressureDecision(
            selected_phase=selected.phase_index,
            scores=scores,
            reason="safety-constrained maximum pressure",
        )
