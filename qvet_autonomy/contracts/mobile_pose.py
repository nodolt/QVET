"""Mobile device pose and motion contract."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite, sqrt
from typing import ClassVar

from ._base import AutonomyContract
from ._validation import (
    require_confidence,
    require_identifier,
    require_non_negative,
    require_optional_group,
)

Vector3 = tuple[float, float, float]
Quaternion = tuple[float, float, float, float]
# Upper-triangular 3x3 covariance matrix: [xx (0), xy (1), xz (2), yy (3), yz (4), zz (5)].
# Diagonal variance elements are indices 0, 3, and 5.
Covariance6 = tuple[float, float, float, float, float, float]


def _optional_tuple(
    payload: Mapping[str, object], key: str, size: int
) -> tuple[float, ...] | None:
    raw = payload.get(key)
    if raw is None:
        return None
    if not isinstance(raw, list) or len(raw) != size:
        raise TypeError(f"{key} must contain {size} numeric values")
    return tuple(float(item) for item in raw)


@dataclass(frozen=True, slots=True, kw_only=True)
class MobilePoseV1(AutonomyContract):
    schema: ClassVar[str] = "qvet.mobile_pose/1"
    session_id: str
    seq: int
    device_monotonic_ns: int
    utc_ns: int | None
    utc_uncertainty_ns: int | None
    utc_confidence: float
    lat_deg: float | None
    lon_deg: float | None
    alt_m: float | None
    position_confidence: float
    orientation_enu_xyzw: Quaternion | None
    orientation_confidence: float
    velocity_enu_mps: Vector3 | None
    velocity_confidence: float
    position_covariance_m2: Covariance6 | None
    orientation_covariance_rad2: Covariance6 | None
    source: str

    def __post_init__(self) -> None:
        require_identifier(self.session_id, "session_id")
        require_identifier(self.source, "source")
        require_non_negative(self.seq, "seq")
        require_non_negative(self.device_monotonic_ns, "device_monotonic_ns")
        require_optional_group(
            (self.utc_ns, self.utc_uncertainty_ns), self.utc_confidence, "utc"
        )
        require_optional_group(
            (self.lat_deg, self.lon_deg, self.alt_m),
            self.position_confidence,
            "position",
        )
        require_optional_group(
            (self.orientation_enu_xyzw,),
            self.orientation_confidence,
            "orientation",
        )
        require_optional_group(
            (self.velocity_enu_mps,), self.velocity_confidence, "velocity"
        )
        if self.utc_ns is not None:
            require_non_negative(self.utc_ns, "utc_ns")
            assert self.utc_uncertainty_ns is not None
            require_non_negative(self.utc_uncertainty_ns, "utc_uncertainty_ns")
        if self.lat_deg is not None:
            assert self.lon_deg is not None and self.alt_m is not None
            if (
                not -90.0 <= self.lat_deg <= 90.0
                or not -180.0 <= self.lon_deg <= 180.0
            ):
                raise ValueError("WGS84 latitude or longitude is outside its valid range")
            if not isfinite(self.alt_m):
                raise ValueError("alt_m must be finite")
        if self.orientation_enu_xyzw is not None:
            magnitude = sqrt(sum(value * value for value in self.orientation_enu_xyzw))
            if not 0.99 <= magnitude <= 1.01:
                raise ValueError("ENU orientation quaternion must be normalized")
        for covariance, name in (
            (self.position_covariance_m2, "position_covariance_m2"),
            (self.orientation_covariance_rad2, "orientation_covariance_rad2"),
        ):
            if covariance is not None:
                diagonal = (covariance[0], covariance[3], covariance[5])
                if any(value < 0.0 for value in diagonal):
                    raise ValueError(f"{name} diagonal values must be non-negative")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> MobilePoseV1:
        cls.check_header(payload)
        utc = payload.get("utc_ns")
        uncertainty = payload.get("utc_uncertainty_ns")
        latitude = payload.get("lat_deg")
        longitude = payload.get("lon_deg")
        altitude = payload.get("alt_m")
        orientation = _optional_tuple(payload, "orientation_enu_xyzw", 4)
        velocity = _optional_tuple(payload, "velocity_enu_mps", 3)
        position_covariance = _optional_tuple(
            payload, "position_covariance_m2", 6
        )
        orientation_covariance = _optional_tuple(
            payload, "orientation_covariance_rad2", 6
        )
        return cls(
            session_id=str(payload["session_id"]),
            seq=int(payload["seq"]),
            device_monotonic_ns=int(payload["device_monotonic_ns"]),
            utc_ns=None if utc is None else int(utc),
            utc_uncertainty_ns=None if uncertainty is None else int(uncertainty),
            utc_confidence=float(payload["utc_confidence"]),
            lat_deg=None if latitude is None else float(latitude),
            lon_deg=None if longitude is None else float(longitude),
            alt_m=None if altitude is None else float(altitude),
            position_confidence=float(payload["position_confidence"]),
            orientation_enu_xyzw=(
                None
                if orientation is None
                else (orientation[0], orientation[1], orientation[2], orientation[3])
            ),
            orientation_confidence=float(payload["orientation_confidence"]),
            velocity_enu_mps=(
                None if velocity is None else (velocity[0], velocity[1], velocity[2])
            ),
            velocity_confidence=float(payload["velocity_confidence"]),
            position_covariance_m2=(
                None
                if position_covariance is None
                else (
                    position_covariance[0],
                    position_covariance[1],
                    position_covariance[2],
                    position_covariance[3],
                    position_covariance[4],
                    position_covariance[5],
                )
            ),
            orientation_covariance_rad2=(
                None
                if orientation_covariance is None
                else (
                    orientation_covariance[0],
                    orientation_covariance[1],
                    orientation_covariance[2],
                    orientation_covariance[3],
                    orientation_covariance[4],
                    orientation_covariance[5],
                )
            ),
            source=str(payload["source"]),
        )
