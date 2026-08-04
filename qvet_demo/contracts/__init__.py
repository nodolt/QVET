"""Versioned canonical contracts at the QVET hardware and AI boundary."""

from .control_proposal import ControlProposalV1, ControllerCommandV1
from .controller_feedback import ControllerFeedbackV1
from .corridor_sync import CorridorSyncV1, OutgoingPlatoonV1
from .health import NodeHealthV1, SensorHealthV1
from .intersection_state import (
    HealthStateV1,
    IntersectionStateV1,
    LaneGroupStateV1,
    MovementStateV1,
    NeighborStateV1,
)
from .radar import RadarCalibrationV1, RadarFrameV1, RadarPointV1
from .signal_plan import MovementV1, SignalPlanV1, StageV1
from .track import TrackFrameV1, TrackV1

__all__ = [
    "ControlProposalV1",
    "ControllerCommandV1",
    "ControllerFeedbackV1",
    "CorridorSyncV1",
    "HealthStateV1",
    "IntersectionStateV1",
    "LaneGroupStateV1",
    "MovementStateV1",
    "MovementV1",
    "NeighborStateV1",
    "NodeHealthV1",
    "OutgoingPlatoonV1",
    "RadarCalibrationV1",
    "RadarFrameV1",
    "RadarPointV1",
    "SensorHealthV1",
    "SignalPlanV1",
    "StageV1",
    "TrackFrameV1",
    "TrackV1",
]
