"""Canonical sensor and edge-node health contracts."""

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
    require_ratio,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SensorHealthV1(JsonContract):
    schema: ClassVar[str] = "qvet.sensor_health/1"
    sensor_id: str
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    status: str
    packet_loss_ratio: float = 0.0
    clock_uncertainty_us: int = 0
    temperature_c: float | None = None

    def __post_init__(self) -> None:
        require_identifier(self.sensor_id, "sensor_id")
        require_identifier(self.status, "status")
        require_non_negative(self.ts_monotonic_ns, "ts_monotonic_ns")
        require_non_negative(self.ts_utc_ns, "ts_utc_ns")
        require_non_negative(self.clock_uncertainty_us, "clock_uncertainty_us")
        require_ratio(self.packet_loss_ratio, "packet_loss_ratio")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="sensor health",
        )
        if self.temperature_c is not None:
            require_finite(self.temperature_c, "temperature_c")

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> SensorHealthV1:
        cls._check_schema(payload)
        temperature = payload.get("temperature_c")
        return cls(
            sensor_id=str(payload["sensor_id"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            status=str(payload["status"]),
            packet_loss_ratio=float(payload.get("packet_loss_ratio", 0.0)),
            clock_uncertainty_us=int(payload.get("clock_uncertainty_us", 0)),
            temperature_c=None if temperature is None else float(temperature),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class NodeHealthV1(JsonContract):
    schema: ClassVar[str] = "qvet.node_health/1"
    node_id: str
    ts_monotonic_ns: int
    ts_utc_ns: int
    age_ms: int
    confidence: float
    valid: bool
    sensors: tuple[SensorHealthV1, ...]
    edge_cpu_pct: float
    edge_temp_c: float
    clock_offset_us: int
    clock_uncertainty_us: int
    degraded: bool

    def __post_init__(self) -> None:
        require_identifier(self.node_id, "node_id")
        require_non_negative(self.ts_monotonic_ns, "ts_monotonic_ns")
        require_non_negative(self.ts_utc_ns, "ts_utc_ns")
        require_non_negative(self.clock_uncertainty_us, "clock_uncertainty_us")
        require_finite(self.edge_temp_c, "edge_temp_c")
        if not 0.0 <= self.edge_cpu_pct <= 100.0:
            raise ValueError("edge_cpu_pct must be within [0, 100]")
        require_contract_state(
            age_ms=self.age_ms,
            confidence=self.confidence,
            valid=self.valid,
            name="node health",
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> NodeHealthV1:
        cls._check_schema(payload)
        raw_sensors = payload["sensors"]
        if not isinstance(raw_sensors, list):
            raise TypeError("node health sensors must be a list")
        return cls(
            node_id=str(payload["node_id"]),
            ts_monotonic_ns=int(payload["ts_monotonic_ns"]),
            ts_utc_ns=int(payload["ts_utc_ns"]),
            age_ms=int(payload["age_ms"]),
            confidence=float(payload["confidence"]),
            valid=bool(payload["valid"]),
            sensors=tuple(
                SensorHealthV1.from_dict(item)
                for item in raw_sensors
                if isinstance(item, Mapping)
            ),
            edge_cpu_pct=float(payload["edge_cpu_pct"]),
            edge_temp_c=float(payload["edge_temp_c"]),
            clock_offset_us=int(payload["clock_offset_us"]),
            clock_uncertainty_us=int(payload["clock_uncertainty_us"]),
            degraded=bool(payload["degraded"]),
        )
