"""Adapters: raw inputs → normalized TrafficState."""

from __future__ import annotations

from typing import Any

import numpy as np

from qvet_demo.decision_engine.pressure_model import extract_lane_queues
from qvet_demo.perception.density_estimator import density_label
from qvet_demo.state.traffic_state import TrafficState


def from_camera_frame(
    *,
    camera_id: str = "cam_demo_01",
    visible_vehicles: int,
    total_crossed: int,
    density: str | None = None,
    confirmed_tracks: int | None = None,
    state_confidence: str = "medium",
    flow_by_line: dict[str, int] | None = None,
    lane_density: dict[str, str] | None = None,
) -> TrafficState:
    queue = confirmed_tracks if confirmed_tracks is not None else visible_vehicles
    est_density = density or density_label(queue)
    flow_lines = flow_by_line or {}
    return TrafficState(
        intersection_id=camera_id,
        source="camera",
        visible_vehicles=visible_vehicles,
        queue_proxy=queue,
        flow_rate=total_crossed,
        density=est_density,
        state_confidence=state_confidence,
        metadata={
            "camera_id": camera_id,
            "input_source": "camera",
            "confirmed_tracks": confirmed_tracks if confirmed_tracks is not None else queue,
            "visible_vehicles_now": visible_vehicles,
            "lane_density": est_density,
            "lane_density_by_id": lane_density or {},
            "estimated_queue": queue,
            "flow_count_total": total_crossed,
            "flow_by_line": flow_lines,
            "state_confidence": state_confidence,
            "next_step": "send normalized state to adaptive signal controller",
        },
    )


def format_camera_state_example(state: TrafficState) -> list[str]:
    """Lines for terminal / logs showing normalized camera state for operators."""
    meta = state.metadata
    lines = [
        f"camera_id={meta.get('camera_id', state.intersection_id)}",
        f"in_zone_now={meta.get('visible_vehicles_now', state.visible_vehicles)}",
        f"stable_tracks={meta.get('confirmed_tracks', state.queue_proxy)}",
        f"vehicles_crossed_total={meta.get('flow_count_total', state.flow_rate)}",
    ]
    flow_by_line = meta.get("flow_by_line") or {}
    for line_id, count in flow_by_line.items():
        lines.append(f"flow_{line_id}={count}")
    lane_density = meta.get("lane_density_by_id") or {}
    for lane_id, label in lane_density.items():
        lines.append(f"{lane_id}_density={label}")
    lines.extend(
        [
            f"density_estimate={state.density}",
            f"state_confidence={state.state_confidence}",
            "input_source=camera",
            f"next_step={meta.get('next_step', 'send normalized state to adaptive signal controller')}",
        ]
    )
    return lines


def from_sumo_observation(
    ts_id: str,
    observation: Any,
    num_green_phases: int,
) -> TrafficState:
    obs = np.asarray(observation, dtype=np.float32).flatten()
    queues = extract_lane_queues(obs, num_green_phases)
    queue_proxy = int(sum(queues))
    return TrafficState(
        intersection_id=ts_id,
        source="simulation",
        visible_vehicles=queue_proxy,
        queue_proxy=queue_proxy,
        flow_rate=0,
        density=density_label(queue_proxy),
        lane_queues=queues,
        metadata={"num_green_phases": num_green_phases},
    )
