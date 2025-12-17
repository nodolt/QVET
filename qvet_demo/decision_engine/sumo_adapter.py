"""SUMO adapter for capacity-aware coordinated max-pressure inputs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from typing import Protocol

from qvet_demo.decision_engine.coordinated_max_pressure import (
    CoordinatedMaxPressureController,
    LaneState,
    Movement,
    PhasePlan,
    PressureDecision,
)


class _LaneApi(Protocol):
    def getLastStepHaltingNumber(self, lane_id: str) -> float: ...

    def getLength(self, lane_id: str) -> float: ...


def _lane_state(lane_api: _LaneApi, lane_id: str) -> LaneState:
    queue = max(float(lane_api.getLastStepHaltingNumber(lane_id)), 0.0)
    capacity = max(float(lane_api.getLength(lane_id)) / 7.5, 1.0)
    return LaneState(lane_id, queue=queue, capacity=capacity)


def select_sumo_coordinated_phase(
    traffic_signal: object,
    *,
    current_phase: int,
    coordination_bias: dict[int, float] | None = None,
) -> PressureDecision | None:
    green_phases = getattr(traffic_signal, "green_phases", None)
    sumo = getattr(traffic_signal, "sumo", None)
    signal_id = getattr(traffic_signal, "id", None)
    if (
        not isinstance(green_phases, Sequence)
        or not green_phases
        or sumo is None
        or signal_id is None
    ):
        return None
    trafficlight_api = getattr(sumo, "trafficlight", None)
    lane_api = getattr(sumo, "lane", None)
    if trafficlight_api is None or lane_api is None:
        return None
    controlled_links = trafficlight_api.getControlledLinks(signal_id)
    if not isinstance(controlled_links, Sequence):
        return None

    link_pairs: list[tuple[str, str] | None] = []
    outgoing_count: Counter[str] = Counter()
    for link in controlled_links:
        if not link or not link[0] or len(link[0]) < 2:
            link_pairs.append(None)
            continue
        incoming, outgoing = str(link[0][0]), str(link[0][1])
        link_pairs.append((incoming, outgoing))
        outgoing_count[incoming] += 1

    lanes: dict[str, LaneState] = {}
    phases: list[PhasePlan] = []
    for phase_index, phase in enumerate(green_phases):
        state = getattr(phase, "state", "")
        movements: list[Movement] = []
        seen: set[tuple[str, str]] = set()
        for link_index, indication in enumerate(state):
            if indication not in ("G", "g") or link_index >= len(link_pairs):
                continue
            pair = link_pairs[link_index]
            if pair is None or pair in seen:
                continue
            seen.add(pair)
            incoming, outgoing = pair
            lanes.setdefault(incoming, _lane_state(lane_api, incoming))
            lanes.setdefault(outgoing, _lane_state(lane_api, outgoing))
            movements.append(
                Movement(
                    incoming_lane=incoming,
                    outgoing_lane=outgoing,
                    turning_ratio=1.0 / max(outgoing_count[incoming], 1),
                )
            )
        if movements:
            phases.append(PhasePlan(phase_index, tuple(movements)))
    if not phases:
        return None

    phase_ids = frozenset(phase.phase_index for phase in phases)
    transitions = {phase.phase_index: phase_ids for phase in phases}
    safe_current = (
        current_phase if current_phase in phase_ids else phases[0].phase_index
    )
    return CoordinatedMaxPressureController().select_phase(
        phases=tuple(phases),
        lanes=lanes,
        current_phase=safe_current,
        allowed_transitions=transitions,
        coordination_bias=coordination_bias,
    )
