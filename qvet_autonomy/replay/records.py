"""Typed capture-plane records stored in QVET Autonomy MCAP sessions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from typing import ClassVar

from qvet_autonomy.contracts._base import AutonomyContract, JsonValue, serialize_value
from qvet_autonomy.contracts._validation import (
    require_confidence,
    require_identifier,
    require_non_negative,
    require_optional_group,
)
from qvet_autonomy.contracts.mobile_observation import MobileObservationV1
from qvet_autonomy.perception.radar_adapter import RadarFrameSI

Vector3 = tuple[float, float, float]


def _require_finite_vector(vector: Vector3 | None, name: str) -> None:
    if vector is not None and not all(isfinite(value) for value in vector):
        raise ValueError(f"{name} values must be finite")


@dataclass(frozen=True, slots=True)
class RadarObservationRecord:
    """A normalized observation paired with its radar frame payload."""

    observation: MobileObservationV1
    radar_frame: RadarFrameSI

    def __post_init__(self) -> None:
        if self.observation.sensor_id != self.radar_frame.sensor_id:
            raise ValueError("radar observation sensor identifiers must match")

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "observation": self.observation.to_dict(),
            "radar_frame": serialize_value(self.radar_frame),
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class ImuSampleV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.imu_sample/1"
    session_id: str
    seq: int
    device_monotonic_ns: int
    utc_ns: int | None
    coordinate_frame: str
    acceleration_mps2: Vector3 | None
    acceleration_confidence: float
    angular_velocity_rps: Vector3 | None
    angular_velocity_confidence: float

    def __post_init__(self) -> None:
        require_identifier(self.session_id, "session_id")
        require_non_negative(self.seq, "seq")
        require_non_negative(self.device_monotonic_ns, "device_monotonic_ns")
        if self.utc_ns is not None:
            require_non_negative(self.utc_ns, "utc_ns")
        if self.coordinate_frame != "device_body":
            raise ValueError("IMU coordinate_frame must be device_body")
        require_optional_group(
            (self.acceleration_mps2,),
            self.acceleration_confidence,
            "acceleration",
        )
        require_optional_group(
            (self.angular_velocity_rps,),
            self.angular_velocity_confidence,
            "angular_velocity",
        )
        _require_finite_vector(self.acceleration_mps2, "acceleration_mps2")
        _require_finite_vector(self.angular_velocity_rps, "angular_velocity_rps")


@dataclass(frozen=True, slots=True, kw_only=True)
class DeviceHealthV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.device_health/1"
    session_id: str
    seq: int
    device_monotonic_ns: int
    battery_soc_pct: float
    battery_voltage_mv: int
    charging_active: bool
    board_temp_c: float
    radar_temp_c: float
    spool_used_bytes: int
    spool_total_bytes: int
    unuploaded_chunks: int
    cellular_rsrp_dbm: int
    network_rat: str
    modem_connected: bool
    radar_dropped_frames: int
    confidence: float

    def __post_init__(self) -> None:
        require_identifier(self.session_id, "session_id")
        require_identifier(self.network_rat, "network_rat")
        for value, name in (
            (self.seq, "seq"),
            (self.device_monotonic_ns, "device_monotonic_ns"),
            (self.battery_voltage_mv, "battery_voltage_mv"),
            (self.spool_used_bytes, "spool_used_bytes"),
            (self.spool_total_bytes, "spool_total_bytes"),
            (self.unuploaded_chunks, "unuploaded_chunks"),
            (self.radar_dropped_frames, "radar_dropped_frames"),
        ):
            require_non_negative(value, name)
        if not 0.0 <= self.battery_soc_pct <= 100.0:
            raise ValueError("battery_soc_pct must be within [0, 100]")
        if self.spool_total_bytes == 0:
            raise ValueError("spool_total_bytes must be positive")
        if self.spool_used_bytes > self.spool_total_bytes:
            raise ValueError("spool usage cannot exceed capacity")
        if not isfinite(self.board_temp_c) or not isfinite(self.radar_temp_c):
            raise ValueError("device temperatures must be finite")
        require_confidence(self.confidence)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeviceConfigV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.device_config/1"
    session_id: str
    configured_at_ns: int
    sensor_config_hash: str
    firmware_version: str
    capture_profile: str
    radar_frequency_band_ghz: str
    source_dataset: str | None = None
    source_license: str | None = None
    source_attribution: str | None = None
    source_url: str | None = None

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> DeviceConfigV1:
        cls.check_header(payload)

        def text(key: str) -> str:
            value = payload.get(key)
            if not isinstance(value, str):
                raise TypeError(f"device configuration requires a string {key}")
            return value

        def optional(key: str) -> str | None:
            return None if payload.get(key) is None else text(key)

        configured_at = payload.get("configured_at_ns")
        if type(configured_at) is not int:
            raise TypeError("configured_at_ns must be an integer")
        return cls(
            session_id=text("session_id"),
            configured_at_ns=configured_at,
            sensor_config_hash=text("sensor_config_hash"),
            firmware_version=text("firmware_version"),
            capture_profile=text("capture_profile"),
            radar_frequency_band_ghz=text("radar_frequency_band_ghz"),
            source_dataset=optional("source_dataset"),
            source_license=optional("source_license"),
            source_attribution=optional("source_attribution"),
            source_url=optional("source_url"),
        )

    def __post_init__(self) -> None:
        require_identifier(self.session_id, "session_id")
        require_identifier(self.firmware_version, "firmware_version")
        require_non_negative(self.configured_at_ns, "configured_at_ns")
        if not self.sensor_config_hash.startswith("sha256:"):
            raise ValueError("sensor_config_hash must use a sha256 prefix")
        digest = self.sensor_config_hash.removeprefix("sha256:")
        if len(digest) != 64:
            raise ValueError("sensor_config_hash must contain a 32-byte digest")
        try:
            bytes.fromhex(digest)
        except ValueError as exc:
            raise ValueError("sensor_config_hash must be hexadecimal") from exc
        if self.capture_profile not in {"NORMAL", "DIAGNOSTIC", "RAW_BENCH"}:
            raise ValueError("capture_profile is not supported")
        if self.radar_frequency_band_ghz != "76-81":
            raise ValueError("radar frequency band must be 76-81 GHz")
        provenance = (
            self.source_dataset,
            self.source_license,
            self.source_attribution,
            self.source_url,
        )
        if any(value is None for value in provenance) and not all(
            value is None for value in provenance
        ):
            raise ValueError("source provenance must be complete or entirely absent")
        for value in provenance:
            if value is not None:
                require_identifier(value, "source provenance")
