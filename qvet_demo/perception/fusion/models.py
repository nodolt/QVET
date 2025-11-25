"""Metadata-only sensor-fusion contracts."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

VehicleClass = str


@dataclass(frozen=True, slots=True)
class BoundingBox2D:
    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        if not all(
            isfinite(value) for value in (self.left, self.top, self.right, self.bottom)
        ):
            raise ValueError("bounding-box values must be finite")
        if self.right <= self.left or self.bottom <= self.top:
            raise ValueError("bounding box must have positive area")

    @property
    def area(self) -> float:
        return (self.right - self.left) * (self.bottom - self.top)

    @property
    def center(self) -> tuple[float, float]:
        return ((self.left + self.right) / 2.0, (self.top + self.bottom) / 2.0)


@dataclass(frozen=True, slots=True)
class CameraDetection:
    detection_id: str
    bounding_box: BoundingBox2D
    classification: VehicleClass
    confidence: float

    def __post_init__(self) -> None:
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be within [0, 1]")


@dataclass(frozen=True, slots=True)
class ProjectedRadarTrack:
    track_id: str
    projected_box: BoundingBox2D
    centroid_3d: tuple[float, float, float]
    velocity_2d: tuple[float, float]
    image_covariance: tuple[tuple[float, float], tuple[float, float]]
    approach_lane: str
    bounding_volume_m: tuple[float, float, float] = (4.5, 2.0, 1.8)


@dataclass(frozen=True, slots=True)
class FusedTrack:
    track_id: str
    timestamp_us: int
    centroid_3d: tuple[float, float, float]
    bounding_volume_m: tuple[float, float, float]
    approach_lane: str
    velocity_2d: tuple[float, float]
    classification: VehicleClass
    classification_confidence: float
    association_cost: float
