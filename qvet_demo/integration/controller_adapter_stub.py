"""Backward-compatible dry-run adapter for demos without a controller."""

from __future__ import annotations

from dataclasses import dataclass

from qvet_demo.state.traffic_state import TrafficState
from qvet_demo.telemetry.event_logger import get_logger


@dataclass
class SignalCommand:
    intersection_id: str
    phase: int
    duration_sec: int | None = None


class ControllerAdapterStub:
    """Log legacy single-phase commands without opening a cabinet connection."""

    def apply_phase(self, command: SignalCommand) -> None:
        log = get_logger()
        log.pilot(
            f"[STUB] would send phase={command.phase} to intersection={command.intersection_id} "
            f"(duration={command.duration_sec})"
        )

    def read_state(self, intersection_id: str) -> TrafficState:
        log = get_logger()
        log.pilot(
            f"[STUB] would poll controller state for intersection={intersection_id}"
        )
        return TrafficState(intersection_id=intersection_id, source="api_stub")
