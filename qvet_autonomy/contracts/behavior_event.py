"""Explainable behavior events extracted from mobile trajectories."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import require_confidence, require_identifier, require_non_negative

EVENT_TYPES = frozenset(("STOP", "ACCELERATE", "DECELERATE", "TURN"))


@dataclass(frozen=True, slots=True)
class TrajectoryPointV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.trajectory_point/1"
    time_ns: int
    x_m: float
    y_m: float
    z_m: float

    def __post_init__(self) -> None:
        require_non_negative(self.time_ns, "time_ns")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> TrajectoryPointV1:
        cls.check_header(payload)
        return cls(
            int(payload["time_ns"]),
            float(payload["x_m"]),
            float(payload["y_m"]),
            float(payload["z_m"]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class BehaviorEventV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.behavior_event/1"
    event_id: str
    event_type: str
    time_start_ns: int
    time_end_ns: int
    coordinate_frame: str
    trajectory: tuple[TrajectoryPointV1, ...]
    road_segment_id: str | None
    actor_class: str
    confidence: float
    algorithm_version: str
    source_session_ids: tuple[str, ...]
    source_chunk_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        for value, name in (
            (self.event_id, "event_id"),
            (self.coordinate_frame, "coordinate_frame"),
            (self.actor_class, "actor_class"),
            (self.algorithm_version, "algorithm_version"),
        ):
            require_identifier(value, name)
        if self.event_type not in EVENT_TYPES:
            raise ValueError(f"unsupported behavior event type: {self.event_type}")
        require_non_negative(self.time_start_ns, "time_start_ns")
        require_non_negative(self.time_end_ns, "time_end_ns")
        if self.time_end_ns < self.time_start_ns or not self.trajectory:
            raise ValueError(
                "behavior event time and trajectory must be non-empty and ordered"
            )
        require_confidence(self.confidence)
        if not self.source_session_ids or not self.source_chunk_ids:
            raise ValueError("behavior event requires source lineage")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> BehaviorEventV1:
        cls.check_header(payload)
        raw_trajectory = payload["trajectory"]
        if not isinstance(raw_trajectory, list):
            raise TypeError("trajectory must be an array")
        segment = payload.get("road_segment_id")
        return cls(
            event_id=str(payload["event_id"]),
            event_type=str(payload["event_type"]),
            time_start_ns=int(payload["time_start_ns"]),
            time_end_ns=int(payload["time_end_ns"]),
            coordinate_frame=str(payload["coordinate_frame"]),
            trajectory=tuple(
                TrajectoryPointV1.from_dict(item)
                for item in raw_trajectory
                if isinstance(item, Mapping)
            ),
            road_segment_id=None if segment is None else str(segment),
            actor_class=str(payload["actor_class"]),
            confidence=float(payload["confidence"]),
            algorithm_version=str(payload["algorithm_version"]),
            source_session_ids=tuple(str(item) for item in payload["source_session_ids"]),
            source_chunk_ids=tuple(str(item) for item in payload["source_chunk_ids"]),
        )
