"""Cloud-normalized radar observation with pose and clock quality."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import require_confidence, require_identifier, require_non_negative


def _validate_reference(reference: str | None, confidence: float, name: str) -> None:
    require_confidence(confidence, f"{name}_confidence")
    if reference is None and confidence != 0.0:
        raise ValueError(f"missing {name} requires 0.0 confidence")
    if reference is not None and confidence == 0.0:
        raise ValueError(f"present {name} requires positive confidence")


@dataclass(frozen=True, slots=True, kw_only=True)
class MobileObservationV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.mobile_observation/1"
    session_id: str
    observation_id: str
    time_ns: int
    pose_ref: str | None
    pose_confidence: float
    sensor_id: str
    coordinate_frame: str
    radar_frame_ref: str | None
    radar_confidence: float
    clock_confidence: float
    quality_confidence: float

    def __post_init__(self) -> None:
        for value, name in (
            (self.session_id, "session_id"),
            (self.observation_id, "observation_id"),
            (self.sensor_id, "sensor_id"),
            (self.coordinate_frame, "coordinate_frame"),
        ):
            require_identifier(value, name)
        require_non_negative(self.time_ns, "time_ns")
        _validate_reference(self.pose_ref, self.pose_confidence, "pose_ref")
        _validate_reference(
            self.radar_frame_ref, self.radar_confidence, "radar_frame_ref"
        )
        require_confidence(self.clock_confidence, "clock_confidence")
        require_confidence(self.quality_confidence, "quality_confidence")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> MobileObservationV1:
        cls.check_header(payload)
        pose_ref = payload.get("pose_ref")
        radar_ref = payload.get("radar_frame_ref")
        return cls(
            session_id=str(payload["session_id"]),
            observation_id=str(payload["observation_id"]),
            time_ns=int(payload["time_ns"]),
            pose_ref=None if pose_ref is None else str(pose_ref),
            pose_confidence=float(payload["pose_confidence"]),
            sensor_id=str(payload["sensor_id"]),
            coordinate_frame=str(payload["coordinate_frame"]),
            radar_frame_ref=None if radar_ref is None else str(radar_ref),
            radar_confidence=float(payload["radar_confidence"]),
            clock_confidence=float(payload["clock_confidence"]),
            quality_confidence=float(payload["quality_confidence"]),
        )
