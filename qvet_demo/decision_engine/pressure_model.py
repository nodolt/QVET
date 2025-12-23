"""Queue pressure model for phase selection."""

from __future__ import annotations

from typing import Any

import numpy as np


def current_phase(observation: np.ndarray, num_green_phases: int) -> int:
    if num_green_phases <= 0:
        return 0
    phase_slice = observation[:num_green_phases]
    if len(phase_slice) == 0:
        return 0
    return int(np.argmax(phase_slice))


def extract_lane_queues(observation: np.ndarray, num_green_phases: int) -> list[float]:
    prefix_len = num_green_phases + 1
    payload_len = len(observation) - prefix_len
    if payload_len <= 1:
        return []
    lane_count = payload_len // 2
    if lane_count <= 0:
        return []
    queue_start = prefix_len + lane_count
    queue_end = queue_start + lane_count
    return [float(v) for v in observation[queue_start:queue_end]]


def phase_pressure_scores(lane_queues: list[float], num_green_phases: int) -> list[float]:
    if not lane_queues or num_green_phases <= 0:
        return [0.0] * max(num_green_phases, 1)
    grouped = np.array_split(np.asarray(lane_queues, dtype=np.float32), num_green_phases)
    return [float(g.sum()) for g in grouped]


def phase_pressure_scores_for_signal(traffic_signal: Any, lane_queues: list[float]) -> list[float]:
    """Score each green phase by queue on lanes that phase actually serves."""
    green_phases = getattr(traffic_signal, "green_phases", None)
    if not green_phases:
        return phase_pressure_scores(lane_queues, getattr(traffic_signal, "num_green_phases", 1))

    lanes = list(getattr(traffic_signal, "lanes", []))
    lane_index = {lane: idx for idx, lane in enumerate(lanes)}
    links = traffic_signal.sumo.trafficlight.getControlledLinks(traffic_signal.id)

    scores: list[float] = []
    for green_phase in green_phases:
        total = 0.0
        state = green_phase.state
        for link_idx, char in enumerate(state):
            if char not in ("G", "g") or link_idx >= len(links):
                continue
            link = links[link_idx]
            if not link:
                continue
            incoming_lane = link[0][0]
            queue_idx = lane_index.get(incoming_lane)
            if queue_idx is not None and queue_idx < len(lane_queues):
                total += lane_queues[queue_idx]
        scores.append(total)

    if not scores:
        return phase_pressure_scores(lane_queues, len(green_phases))
    return scores


def _select_from_scores(
    *,
    cur: int,
    scores: list[float],
    lane_queues: list[float],
    min_delta: float,
) -> tuple[int, dict[str, Any]]:
    num_green_phases = len(scores)
    if num_green_phases <= 1:
        return 0, {
            "current_phase": cur,
            "selected_phase": 0,
            "phase_scores": scores,
            "lane_queues": lane_queues,
            "reason": "Single phase intersection.",
        }

    selected = int(np.argmax(scores))
    if selected != cur and scores[selected] - scores[cur] < min_delta:
        selected = cur

    return selected, {
        "current_phase": cur,
        "selected_phase": selected,
        "phase_scores": scores,
        "lane_queues": lane_queues,
        "reason": "highest queue pressure",
    }


def select_phase_by_pressure(
    observation: Any,
    num_green_phases: int,
    *,
    min_delta: float = 0.02,
    traffic_signal: Any | None = None,
) -> tuple[int, dict[str, Any]]:
    obs = np.asarray(observation, dtype=np.float32).flatten()
    cur = current_phase(obs, num_green_phases)
    lane_queues = extract_lane_queues(obs, num_green_phases)

    if not lane_queues:
        return cur, {
            "current_phase": cur,
            "selected_phase": cur,
            "phase_scores": [0.0] * max(num_green_phases, 1),
            "lane_queues": lane_queues,
            "reason": "No queue features; holding phase.",
        }

    if traffic_signal is not None and getattr(traffic_signal, "green_phases", None):
        scores = phase_pressure_scores_for_signal(traffic_signal, lane_queues)
    else:
        scores = phase_pressure_scores(lane_queues, num_green_phases)

    return _select_from_scores(
        cur=cur,
        scores=scores,
        lane_queues=lane_queues,
        min_delta=min_delta,
    )
