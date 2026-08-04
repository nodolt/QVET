"""Canonical object tracks with covariance and sensor provenance."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import atan2, hypot
from typing import ClassVar

from ._serialization import JsonContract
from ._validation import (
    require_contract_state,
    require_finite,
    require_identifier,
    require_non_negative,
    require_ratio,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TrackV1(JsonContract):
    schema: ClassVar[str] = "qvet.track/1"
    track_id: str
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    x_m: float
    y_m: float
    z_m: float
    vx_mps: float
    vy_mps: float
    position_covariance: tuple[float, float, float, float]
    source_mask: tuple[str, ...]
    object_class: str = "vehicle"
    class_confidence: float = 1.0
    length_m: float | None = None
    width_m: float | None = None
    approach_id: str | None = None
    lane_id: str | None = None
    distance_to_stopline_m: float | None = None

    def __post_init__(self) -> None:
        require_identifier(self.track_id, "track_id")
        require_identifier(self.object_class, "object_class")
        require_non_negative(self.ts_monotonic_ns, "ts_monotonic_ns")
        require_non_negative(self.ts_utc_ns, "ts_utc_ns")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="track",
        )
        require_ratio(self.class_confidence, "class_confidence")
        for value, name in (
            (self.x_m, "x_m"),
            (self.y_m, "y_m"),
            (self.z_m, "z_m"),
            (self.vx_mps, "vx_mps"),
            (self.vy_mps, "vy_mps"),
        ):
            require_finite(value, name)
        if len(self.position_covariance) != 4:
            raise ValueError("position_covariance must contain four matrix values")
        if self.position_covariance[0] <= 0.0 or self.position_covariance[3] <= 0.0:
            raise ValueError("position covariance diagonal must be positive")
        if not self.source_mask or any(not source for source in self.source_mask):
            raise ValueError("source_mask must contain at least one sensor")
        if tuple(sorted(set(self.source_mask))) != self.source_mask:
            raise ValueError("source_mask must be sorted and unique")
        for value, name in ((self.length_m, "length_m"), (self.width_m, "width_m")):
            if value is not None and value <= 0.0:
                raise ValueError(f"{name} must be positive when provided")

    @property
    def speed_mps(self) -> float:
        return hypot(self.vx_mps, self.vy_mps)

    @property
    def heading_rad(self) -> float:
        return atan2(self.vy_mps, self.vx_mps)

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> TrackV1:
        cls._check_schema(payload)
        covariance = payload.get("position_covariance")
        sources = payload.get("source_mask")
        if not isinstance(covariance, list) or not isinstance(sources, list):
            raise TypeError("track covariance and source_mask must be lists")
        length = payload.get("length_m")
        width = payload.get("width_m")
        distance = payload.get("distance_to_stopline_m")
        approach = payload.get("approach_id")
        lane = payload.get("lane_id")
        return cls(
            track_id=str(payload["track_id"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            x_m=float(payload["x_m"]),
            y_m=float(payload["y_m"]),
            z_m=float(payload["z_m"]),
            vx_mps=float(payload["vx_mps"]),
            vy_mps=float(payload["vy_mps"]),
            position_covariance=tuple(float(item) for item in covariance),
            source_mask=tuple(str(item) for item in sources),
            object_class=str(payload.get("object_class", "vehicle")),
            class_confidence=float(payload.get("class_confidence", 1.0)),
            length_m=None if length is None else float(length),
            width_m=None if width is None else float(width),
            approach_id=None if approach is None else str(approach),
            lane_id=None if lane is None else str(lane),
            distance_to_stopline_m=None if distance is None else float(distance),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TrackFrameV1(JsonContract):
    schema: ClassVar[str] = "qvet.track_frame/1"
    node_id: str
    frame_seq: int
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    tracks: tuple[TrackV1, ...]
    source_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        require_identifier(self.node_id, "node_id")
        for value, name in (
            (self.frame_seq, "frame_seq"),
            (self.ts_monotonic_ns, "ts_monotonic_ns"),
            (self.ts_utc_ns, "ts_utc_ns"),
        ):
            require_non_negative(value, name)
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="track frame",
        )
        if tuple(sorted(set(self.source_ids))) != self.source_ids:
            raise ValueError("source_ids must be sorted and unique")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> TrackFrameV1:
        cls._check_schema(payload)
        raw_tracks = payload["tracks"]
        sources = payload["source_ids"]
        if not isinstance(raw_tracks, list) or not isinstance(sources, list):
            raise TypeError("track frame arrays must be lists")
        tracks = tuple(
            TrackV1.from_dict(track)
            for track in raw_tracks
            if isinstance(track, Mapping)
        )
        return cls(
            node_id=str(payload["node_id"]),
            frame_seq=int(payload["frame_seq"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            tracks=tracks,
            source_ids=tuple(str(item) for item in sources),
        )
