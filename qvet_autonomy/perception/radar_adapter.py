"""Narrow adapter from reusable QVET radar primitives into autonomy SI data."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from qvet_demo.perception.radar.models import RadarFrame, RadarPoint

CartesianRadarDetection = tuple[float, float, float, float, float, float]


@dataclass(frozen=True, slots=True)
class RadarPointSI:
    x_m: float
    y_m: float
    z_m: float
    radial_velocity_mps: float | None
    rcs_dbsm: float | None
    snr_db: float | None
    confidence: float
    radial_velocity_confidence: float = 1.0
    power_db: float | None = None


@dataclass(frozen=True, slots=True)
class RadarFrameSI:
    sensor_id: str
    frame_seq: int
    sensor_time_ns: int
    coordinate_frame: str
    frequency_band_ghz: str
    points: tuple[RadarPointSI, ...]
    confidence: float


class QvetRadarAdapter:
    """Convert the existing vendor-neutral radar model without traffic semantics."""

    def __init__(self, *, sensor_id: str) -> None:
        if not sensor_id.strip():
            raise ValueError("sensor_id must not be empty")
        self._sensor_id = sensor_id

    def convert(self, frame: RadarFrame, *, frame_seq: int) -> RadarFrameSI:
        if frame_seq < 0:
            raise ValueError("frame_seq must be non-negative")
        points = tuple(
            RadarPointSI(
                x_m=round(point.cartesian[0], 6) or 0.0,
                y_m=round(point.cartesian[1], 6) or 0.0,
                z_m=round(point.cartesian[2], 6) or 0.0,
                radial_velocity_mps=point.radial_velocity_mps,
                radial_velocity_confidence=1.0,
                rcs_dbsm=point.rcs_dbsm,
                snr_db=point.snr_db,
                power_db=None,
                confidence=1.0,
            )
            for point in frame.points
        )
        return RadarFrameSI(
            sensor_id=self._sensor_id,
            frame_seq=frame_seq,
            sensor_time_ns=frame.timestamp_us * 1_000,
            coordinate_frame="radar_sensor",
            frequency_band_ghz="76-81",
            points=points,
            confidence=1.0 if points else 0.0,
        )

    def convert_cartesian(
        self,
        *,
        sensor_time_ns: int,
        frame_seq: int,
        detections: Iterable[CartesianRadarDetection],
    ) -> RadarFrameSI:
        """Build the reusable raw model, then normalize it through this adapter."""

        if sensor_time_ns < 0:
            raise ValueError("sensor_time_ns must be non-negative")
        raw_points = tuple(
            RadarPoint.from_cartesian(
                x=x_m,
                y=y_m,
                z=z_m,
                radial_velocity_mps=radial_velocity_mps,
                rcs_dbsm=rcs_dbsm,
                snr_db=snr_db,
            )
            for (
                x_m,
                y_m,
                z_m,
                radial_velocity_mps,
                rcs_dbsm,
                snr_db,
            ) in detections
        )
        return self.convert(
            RadarFrame(timestamp_us=sensor_time_ns // 1_000, points=raw_points),
            frame_seq=frame_seq,
        )
