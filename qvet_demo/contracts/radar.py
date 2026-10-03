"""Vendor-neutral radar point, frame, and mounting calibration contracts."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from ._serialization import JsonContract
from ._validation import (
    require_contract_state,
    require_finite,
    require_identifier,
    require_non_negative,
)

Transform4x4 = tuple[
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
    tuple[float, float, float, float],
]


@dataclass(frozen=True, slots=True)
class RadarCalibrationV1:
    sensor_id: str
    intersection_id: str
    transform_sensor_to_intersection: Transform4x4
    residual_error_m: float

    def __post_init__(self) -> None:
        require_identifier(self.sensor_id, "sensor_id")
        require_identifier(self.intersection_id, "intersection_id")
        if len(self.transform_sensor_to_intersection) != 4 or any(
            len(row) != 4 for row in self.transform_sensor_to_intersection
        ):
            raise ValueError("sensor transform must be a 4x4 matrix")
        for row in self.transform_sensor_to_intersection:
            for value in row:
                require_finite(value, "transform value")
        require_non_negative(self.residual_error_m, "residual_error_m")


@dataclass(frozen=True, slots=True, kw_only=True)
class RadarPointV1(JsonContract):
    schema: ClassVar[str] = "qvet.radar_point/1"
    sensor_id: str
    frame_seq: int
    sensor_time_ns: int
    host_rx_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    x_m: float
    y_m: float
    z_m: float
    radial_velocity_mps: float
    snr_db: float
    noise_db: float
    rcs_dbsm: float
    quality_flags: int = 0

    def __post_init__(self) -> None:
        require_identifier(self.sensor_id, "sensor_id")
        for value, name in (
            (self.frame_seq, "frame_seq"),
            (self.sensor_time_ns, "sensor_time_ns"),
            (self.host_rx_monotonic_ns, "host_rx_monotonic_ns"),
            (self.ts_utc_ns, "ts_utc_ns"),
            (self.quality_flags, "quality_flags"),
        ):
            require_non_negative(value, name)
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="radar point",
        )
        for value, name in (
            (self.x_m, "x_m"),
            (self.y_m, "y_m"),
            (self.z_m, "z_m"),
            (self.radial_velocity_mps, "radial_velocity_mps"),
            (self.snr_db, "snr_db"),
            (self.noise_db, "noise_db"),
            (self.rcs_dbsm, "rcs_dbsm"),
        ):
            require_finite(value, name)

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> RadarPointV1:
        cls._check_schema(payload)
        return cls(
            sensor_id=str(payload["sensor_id"]),
            frame_seq=int(payload["frame_seq"]),
            sensor_time_ns=int(payload["sensor_time_ns"]),
            host_rx_monotonic_ns=int(payload["host_rx_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            x_m=float(payload["x_m"]),
            y_m=float(payload["y_m"]),
            z_m=float(payload["z_m"]),
            radial_velocity_mps=float(payload["radial_velocity_mps"]),
            snr_db=float(payload["snr_db"]),
            noise_db=float(payload["noise_db"]),
            rcs_dbsm=float(payload["rcs_dbsm"]),
            quality_flags=int(payload.get("quality_flags", 0)),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RadarFrameV1(JsonContract):
    schema: ClassVar[str] = "qvet.radar_frame/1"
    sensor_id: str
    frame_seq: int
    sensor_time_ns: int
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    clock_uncertainty_us: int
    calibration_id: str
    points: tuple[RadarPointV1, ...]
    packet_loss_since_last: int = 0
    decoder_errors_since_last: int = 0
    sensor_health: str = "OK"

    def __post_init__(self) -> None:
        require_identifier(self.sensor_id, "sensor_id")
        require_identifier(self.calibration_id, "calibration_id")
        require_identifier(self.sensor_health, "sensor_health")
        for value, name in (
            (self.frame_seq, "frame_seq"),
            (self.sensor_time_ns, "sensor_time_ns"),
            (self.ts_monotonic_ns, "ts_monotonic_ns"),
            (self.ts_utc_ns, "ts_utc_ns"),
            (self.clock_uncertainty_us, "clock_uncertainty_us"),
            (self.packet_loss_since_last, "packet_loss_since_last"),
            (self.decoder_errors_since_last, "decoder_errors_since_last"),
        ):
            require_non_negative(value, name)
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="radar frame",
        )
        if any(point.sensor_id != self.sensor_id for point in self.points):
            raise ValueError("radar point sensor_id must match frame sensor_id")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> RadarFrameV1:
        cls._check_schema(payload)
        raw_points = payload["points"]
        if not isinstance(raw_points, list):
            raise TypeError("radar frame points must be a list")
        points = tuple(
            RadarPointV1.from_dict(point)
            for point in raw_points
            if isinstance(point, Mapping)
        )
        return cls(
            sensor_id=str(payload["sensor_id"]),
            frame_seq=int(payload["frame_seq"]),
            sensor_time_ns=int(payload["sensor_time_ns"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            clock_uncertainty_us=int(payload["clock_uncertainty_us"]),
            calibration_id=str(payload["calibration_id"]),
            points=points,
            packet_loss_since_last=int(payload.get("packet_loss_since_last", 0)),
            decoder_errors_since_last=int(payload.get("decoder_errors_since_last", 0)),
            sensor_health=str(payload.get("sensor_health", "OK")),
        )
