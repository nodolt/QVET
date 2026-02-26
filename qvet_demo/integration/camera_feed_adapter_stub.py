"""Stub for live RTSP / municipal camera feed integration."""

from __future__ import annotations

from qvet_demo.state.traffic_state import TrafficState
from qvet_demo.telemetry.event_logger import get_logger


class CameraFeedAdapterStub:
    """Dry-run camera source used when live RTSP ingestion is disabled."""

    def connect(self, stream_url: str) -> None:
        get_logger().pilot(f"[STUB] would open camera stream url={stream_url}")

    def read_traffic_state(self, intersection_id: str) -> TrafficState:
        get_logger().pilot(
            f"[STUB] would sample live frame for intersection={intersection_id}"
        )
        return TrafficState(intersection_id=intersection_id, source="camera_stub")
