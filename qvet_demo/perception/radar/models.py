"""Typed radar measurements and tracked-object outputs."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from math import atan2, cos, hypot, isfinite, sin, sqrt


@dataclass(frozen=True, slots=True)
class RadarPoint:
    range_m: float
    azimuth_rad: float
    elevation_rad: float
    radial_velocity_mps: float
    rcs_dbsm: float
    snr_db: float

    def __post_init__(self) -> None:
        if not all(isfinite(value) for value in self.values()):
            raise ValueError("radar point values must be finite")
        if self.range_m < 0.0:
            raise ValueError("range_m must be non-negative")

    def values(self) -> tuple[float, ...]:
        return (
            self.range_m,
            self.azimuth_rad,
            self.elevation_rad,
            self.radial_velocity_mps,
            self.rcs_dbsm,
            self.snr_db,
        )

    @property
    def cartesian(self) -> tuple[float, float, float]:
        horizontal = self.range_m * cos(self.elevation_rad)
        return (
            horizontal * cos(self.azimuth_rad),
            horizontal * sin(self.azimuth_rad),
            self.range_m * sin(self.elevation_rad),
        )

    @classmethod
    def from_cartesian(
        cls,
        x: float,
        y: float,
        z: float,
        radial_velocity_mps: float,
        rcs_dbsm: float,
        snr_db: float,
    ) -> RadarPoint:
        horizontal = hypot(x, y)
        range_m = sqrt(x * x + y * y + z * z)
        return cls(
            range_m=range_m,
            azimuth_rad=atan2(y, x),
            elevation_rad=atan2(z, horizontal),
            radial_velocity_mps=radial_velocity_mps,
            rcs_dbsm=rcs_dbsm,
            snr_db=snr_db,
        )


@dataclass(frozen=True, slots=True)
class RadarFrame:
    timestamp_us: int
    points: tuple[RadarPoint, ...]

    def __post_init__(self) -> None:
        if self.timestamp_us < 0:
            raise ValueError("timestamp_us must be non-negative")


@dataclass(frozen=True, slots=True)
class RadarCluster:
    cluster_id: int
    centroid_x: float
    centroid_y: float
    centroid_z: float
    radial_velocity_mps: float
    mean_rcs_dbsm: float
    mean_snr_db: float
    extent_x: float
    extent_y: float
    extent_z: float
    point_count: int


class TrackLifecycle(str, Enum):
    TENTATIVE = "tentative"
    CONFIRMED = "confirmed"
    COASTED = "coasted"
    DELETED = "deleted"


@dataclass(frozen=True, slots=True)
class TrackedObject:
    track_id: int
    x: float
    y: float
    vx: float
    vy: float
    covariance: tuple[tuple[float, ...], ...]
    lifecycle: TrackLifecycle
    hits: int
    misses: int
    last_update_us: int
