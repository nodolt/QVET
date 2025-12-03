"""Normalized traffic state for the QVET decision engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TrafficState:
    """
    Source-agnostic traffic snapshot consumed by the decision engine.

    QVET.AI can accept state from simulation (SUMO), camera perception,
    loop detectors, or future controller APIs  -  all mapped to this shape.
    """

    intersection_id: str
    source: str  # "simulation" | "camera" | "api_stub"
    visible_vehicles: int = 0
    queue_proxy: int = 0
    flow_rate: int = 0
    density: str = "low"  # low | medium | high
    state_confidence: str = "medium"  # high | medium | low (camera / sensor quality)
    lane_queues: list[float] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def summary_line(self) -> str:
        return (
            f"intersection={self.intersection_id} "
            f"queue_proxy={self.queue_proxy} flow_rate={self.flow_rate} "
            f"density={self.density} visible={self.visible_vehicles}"
        )
