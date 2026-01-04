"""QVET adaptive signal controller."""

from __future__ import annotations

from typing import Any

import numpy as np

from qvet_demo.decision_engine.pressure_model import (
    current_phase,
    extract_lane_queues,
    select_phase_by_pressure,
)
from qvet_demo.decision_engine.sumo_adapter import select_sumo_coordinated_phase


def choose_phase_from_observation(
    observation: Any,
    num_green_phases: int,
    *,
    min_delta: float = 0.02,
    traffic_signal: Any | None = None,
    coordination_bias: dict[int, float] | None = None,
) -> tuple[int, dict[str, Any]]:
    observation_array = np.asarray(observation, dtype=np.float32).flatten()
    current = current_phase(observation_array, num_green_phases)
    if traffic_signal is not None:
        coordinated = select_sumo_coordinated_phase(
            traffic_signal,
            current_phase=current,
            coordination_bias=coordination_bias,
        )
        if coordinated is not None:
            return coordinated.selected_phase, {
                "current_phase": current,
                "selected_phase": coordinated.selected_phase,
                "phase_scores": [
                    score.adjusted_pressure for score in coordinated.scores
                ],
                "raw_phase_scores": [
                    score.raw_pressure for score in coordinated.scores
                ],
                "spillback_penalties": [
                    score.spillback_penalty for score in coordinated.scores
                ],
                "blocked_receivers": [
                    list(score.blocked_receivers) for score in coordinated.scores
                ],
                "lane_queues": extract_lane_queues(observation_array, num_green_phases),
                "reason": coordinated.reason,
            }
    return select_phase_by_pressure(
        observation,
        num_green_phases,
        min_delta=min_delta,
        traffic_signal=traffic_signal,
    )
