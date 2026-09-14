"""Explainable behavior events extracted from mobile trajectories."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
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
    start_time_ns: int
    end_time_ns: int
    position_enu_m: tuple[float, float, float]
    confidence: float
    metrics: Mapping[str, float]
    session_id: str
    chunk_ids: tuple[str, ...]
    algorithm_version: str

    def __post_init__(self) -> None:
        for value, name in (
            (self.event_id, "event_id"),
            (self.session_id, "session_id"),
            (self.algorithm_version, "algorithm_version"),
        ):
            require_identifier(value, name)
        if len(self.event_id) != 16 or any(
            character not in "0123456789abcdef" for character in self.event_id
        ):
            raise ValueError("event_id must be a 16-character lowercase SHA-256 prefix")
        if self.event_type not in EVENT_TYPES:
            raise ValueError(f"unsupported behavior event type: {self.event_type}")
        require_non_negative(self.start_time_ns, "start_time_ns")
        require_non_negative(self.end_time_ns, "end_time_ns")
        if self.end_time_ns < self.start_time_ns:
            raise ValueError("behavior event timestamps must be ordered")
        if not all(isfinite(value) for value in self.position_enu_m):
            raise ValueError("position_enu_m values must be finite")
        require_confidence(self.confidence)
        required_metrics = {
            "peak_accel_mps2",
            "speed_delta_mps",
            "yaw_change_rad",
            "duration_s",
        }
        if not required_metrics.issubset(self.metrics):
            raise ValueError("behavior event metrics are incomplete")
        if any(not isfinite(value) for value in self.metrics.values()):
            raise ValueError("behavior event metrics must be finite")
        if self.metrics["duration_s"] < 0.0:
            raise ValueError("behavior event duration must be non-negative")
        if not self.chunk_ids:
            raise ValueError("behavior event requires source lineage")
        for chunk_id in self.chunk_ids:
            require_identifier(chunk_id, "chunk_id")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> BehaviorEventV1:
        cls.check_header(payload)
        raw_position = payload["position_enu_m"]
        if not isinstance(raw_position, list) or len(raw_position) != 3:
            raise TypeError("position_enu_m must contain three numeric values")
        raw_metrics = payload["metrics"]
        if not isinstance(raw_metrics, Mapping):
            raise TypeError("metrics must be an object")
        return cls(
            event_id=str(payload["event_id"]),
            event_type=str(payload["event_type"]),
            start_time_ns=int(payload["start_time_ns"]),
            end_time_ns=int(payload["end_time_ns"]),
            position_enu_m=(
                float(raw_position[0]),
                float(raw_position[1]),
                float(raw_position[2]),
            ),
            confidence=float(payload["confidence"]),
            metrics={str(key): float(value) for key, value in raw_metrics.items()},
            session_id=str(payload["session_id"]),
            chunk_ids=tuple(str(item) for item in payload["chunk_ids"]),
            algorithm_version=str(payload["algorithm_version"]),
        )
