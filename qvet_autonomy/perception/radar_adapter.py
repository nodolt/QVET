"""Narrow adapter from reusable QVET radar primitives into autonomy SI data."""

from __future__ import annotations

from dataclasses import dataclass

from qvet_demo.perception.radar.models import RadarFrame


@dataclass(frozen=True, slots=True)
class RadarPointSI:
    x_m: float
    y_m: float
    z_m: float
    radial_velocity_mps: float
    rcs_dbsm: float
    snr_db: float
    confidence: float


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
                x_m=point.cartesian[0],
                y_m=point.cartesian[1],
                z_m=point.cartesian[2],
                radial_velocity_mps=point.radial_velocity_mps,
                rcs_dbsm=point.rcs_dbsm,
                snr_db=point.snr_db,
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
